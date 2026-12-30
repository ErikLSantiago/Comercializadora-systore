from odoo import api, fields, models


class SaleOrder(models.Model):
    _inherit = "sale.order"

    marketplace_retention_total = fields.Monetary(
        "Retención estimada", compute="_compute_marketplace_totals", store=True)
    marketplace_commission_total = fields.Monetary(
        "Comisión estimada", compute="_compute_marketplace_totals", store=True)
    marketplace_shipping_total = fields.Monetary(
        "Envío estimado", compute="_compute_marketplace_totals", store=True)
    marketplace_has_rates = fields.Boolean(compute="_compute_marketplace_totals", store=True)
    marketplace_missing_count = fields.Integer(
        "Líneas sin tarifa", compute="_compute_marketplace_totals", store=True)

    @api.depends("order_line.marketplace_retention", "order_line.marketplace_commission", "order_line.marketplace_shipping",
                 "order_line.marketplace_rate_status")
    def _compute_marketplace_totals(self):
        for order in self:
            lines = order.order_line
            order.marketplace_retention_total = sum(lines.mapped("marketplace_retention"))
            order.marketplace_commission_total = sum(lines.mapped("marketplace_commission"))
            order.marketplace_shipping_total = sum(lines.mapped("marketplace_shipping"))
            order.marketplace_has_rates = any(line.marketplace_rate_status for line in lines)
            order.marketplace_missing_count = sum(
                line.marketplace_rate_status == "missing" for line in lines)

    def _get_marketplace_channel_from_order(self):
        self.ensure_one()
        direct = getattr(self, "channel_binding_id", False)
        if direct:
            return direct
        # El conector puede completar el canal después de vincular el pedido.
        if self.producteca_bindings:
            linked = self.producteca_bindings[0]
            return linked.channel_binding_id or linked.channel_id
        return self.producteca_channel_binding

    def _iter_possible_channel_targets(self, channel):
        if not channel:
            return
        yield (channel._name, channel.id)
        base = getattr(channel, "channel_id", False) or getattr(channel, "channel", False)
        if base:
            yield (base._name, base.id)

    def _get_base_producteca_channel(self, channel):
        if not channel:
            return False
        if channel._name == "producteca.channel":
            return channel
        base = getattr(channel, "channel_id", False) or getattr(channel, "channel", False)
        return base if getattr(base, "_name", "") == "producteca.channel" else False

    def _find_product_channel_config(self, tmpl, channel):
        if not channel:
            return tmpl.env["product.marketplace.fee.config"]
        cfgs = tmpl.marketplace_fee_config_ids
        base_channel = self._get_base_producteca_channel(channel)
        if base_channel:
            cfg = cfgs.filtered(lambda c: c.producteca_channel_id and c.producteca_channel_id.id == base_channel.id)[:1]
            if cfg:
                return cfg
        possible = set("%s,%s" % (m, i) for (m, i) in self._iter_possible_channel_targets(channel))
        return cfgs.filtered(lambda c: c.channel_ref and ("%s,%s" % (c.channel_ref._name, c.channel_ref.id)) in possible)[:1]


def _rate_dependencies(model):
    dependencies = [
        "product_id", "display_type", "is_downpayment", "is_marketplace_fee",
        "order_id.producteca_channel_binding.channel_id", "order_id.currency_id", "order_id.company_id",
        "order_id.producteca_bindings.channel_binding_id.channel_id",
        "order_id.producteca_bindings.channel_id",
    ]
    if "channel_binding_id" in model.env["sale.order"]._fields:
        dependencies.append("order_id.channel_binding_id")
    return dependencies


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    # Identifica las líneas negativas históricas sin generarlas ni modificarlas.
    is_marketplace_fee = fields.Boolean("Cargo histórico de marketplace", default=False, index=True)
    marketplace_rate_status = fields.Selection(
        [("configured", "Configurada"), ("missing", "Sin tarifa")],
        string="Tarifa marketplace", compute="_compute_marketplace_rate", store=True)
    marketplace_category_name = fields.Char(
        "Categoría marketplace", compute="_compute_marketplace_rate", store=True)
    marketplace_retention_percent = fields.Float(
        "Retención (%)", digits=(16, 4), compute="_compute_marketplace_rate", store=True)
    marketplace_retention = fields.Monetary(
        "Retención estimada", compute="_compute_marketplace_amounts", store=True)
    marketplace_percent = fields.Float(
        "Comisión (%)", digits=(16, 2), compute="_compute_marketplace_rate", store=True)
    marketplace_shipping_unit = fields.Float(
        "Envío por unidad", compute="_compute_marketplace_rate", store=True)
    marketplace_commission = fields.Monetary(
        "Comisión estimada", compute="_compute_marketplace_amounts", store=True)
    marketplace_shipping = fields.Monetary(
        "Envío estimado", compute="_compute_marketplace_amounts", store=True)

    @api.depends(_rate_dependencies)
    def _compute_marketplace_rate(self):
        # Conservar la tarifa aplicada aunque después se edite la ficha del producto.
        for line in self:
            order = line.order_id
            category_name, retention = False, 0.0
            status, percent, shipping = False, 0.0, 0.0
            if (order and line.product_id and not line.display_type
                    and not line.is_downpayment and not line.is_marketplace_fee):
                channel = order._get_marketplace_channel_from_order()
                if channel:
                    config = order._find_product_channel_config(
                        line.product_id.product_tmpl_id, channel)
                    status = "configured" if config else "missing"
                    if config:
                        if config.category_id:
                            config = config.category_id
                            category_name = config.name
                        retention = config.retention_percent
                        percent = config.commission_percent
                        shipping = config.shipping_cost
                        if shipping and order.currency_id and config.currency_id != order.currency_id:
                            shipping = config.currency_id._convert(
                                shipping, order.currency_id, order.company_id,
                                fields.Date.to_date(order.date_order) or fields.Date.context_today(order),
                                round=False)
            line.marketplace_category_name = category_name
            line.marketplace_retention_percent = retention
            line.marketplace_rate_status = status
            line.marketplace_percent = percent
            line.marketplace_shipping_unit = shipping

    @api.depends("marketplace_retention_percent", "marketplace_percent", "marketplace_shipping_unit", "price_unit",
                 "product_uom_qty", "discount", "currency_id")
    def _compute_marketplace_amounts(self):
        for line in self:
            qty = line.product_uom_qty
            base = line.price_unit * qty * (1 - line.discount / 100)
            currency = line.currency_id
            line.marketplace_retention = (
                currency.round(base * line.marketplace_retention_percent / 100) if currency else 0.0)
            line.marketplace_commission = (
                currency.round(base * line.marketplace_percent / 100) if currency else 0.0)
            line.marketplace_shipping = (
                currency.round(qty * line.marketplace_shipping_unit) if currency else 0.0)
