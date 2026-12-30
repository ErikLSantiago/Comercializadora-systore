from odoo import api, fields, models


_BADGES = [
    ("no_reference", "Sin referencia"),
    ("loss", "Pérdida"),
    ("flat", "Sin ganancia"),
    ("winning", "Ganando"),
]
_BADGE_HELP = (
    "Gris si faltan datos para clasificar la rentabilidad. "
    "Rojo si hay pérdida. Amarillo desde cero hasta el objetivo inclusive. "
    "Verde si la ganancia supera el objetivo vigente sobre el costo."
)


def _goods_rate_status(line):
    """Solo los bienes participan en el margen."""
    return line.marketplace_rate_status if line.product_id.type == "consu" else False


def _margin_badge(currency, profit, goal):
    # Comparar importes en la moneda de la venta, no porcentajes con bases distintas.
    sign = currency.compare_amounts(profit, 0.0)
    if sign < 0:
        return "loss"
    if not sign:
        return "flat"
    if goal is None:
        return "no_reference"
    return "winning" if currency.compare_amounts(profit, goal) > 0 else "flat"


def _profit(currency, revenue, cost, charges):
    profit = currency.round(revenue - cost - charges)
    return profit, (100 * profit / revenue if revenue else 0.0)


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    marketplace_cost_source = fields.Selection([
        ("lot", "Lote asignado"), ("average", "Promedio general"),
        ("mixed", "Lote y promedio"), ("missing", "Sin costo"),
        ("no_rate", "Sin tarifa"), ("no_sale", "Sin venta positiva"),
    ], string="Origen del costo", compute="_compute_mkp_estimate", groups="base.group_user")
    marketplace_cost = fields.Monetary(
        "Costo estimado", compute="_compute_mkp_estimate", groups="base.group_user")
    marketplace_profit = fields.Monetary(
        "Ganancia estimada", compute="_compute_mkp_estimate", groups="base.group_user")
    marketplace_margin_pct = fields.Float(
        "Margen estimado (%)", digits=(16, 2), compute="_compute_mkp_estimate",
        groups="base.group_user", help="Ganancia sobre el importe de venta después del descuento.")
    marketplace_revenue = fields.Monetary(
        "Venta base", compute="_compute_mkp_estimate", groups="base.group_user")

    marketplace_margin_badge = fields.Selection(
        _BADGES, string="Rentabilidad", compute="_compute_mkp_badge",
        groups="base.group_user", help=_BADGE_HELP)
    marketplace_goal_amount = fields.Monetary(
        "Ganancia objetivo", compute="_compute_mkp_badge", groups="base.group_user")
    marketplace_goal_known = fields.Boolean(
        compute="_compute_mkp_badge", groups="base.group_user")

    @api.depends(
        "marketplace_cost_source", "marketplace_cost", "marketplace_profit", "currency_id",
        "product_id.product_tmpl_id.marketplace_fee_config_ids.producteca_channel_id",
        "product_id.product_tmpl_id.marketplace_fee_config_ids.channel_ref",
        "product_id.product_tmpl_id.marketplace_fee_config_ids.target_percent",
        "product_id.product_tmpl_id.marketplace_fee_config_ids.category_id.target_percent")
    def _compute_mkp_badge(self):
        for line in self:
            goal = None
            badge = "no_reference" if line.marketplace_cost_source else False
            if line.marketplace_cost_source in ("lot", "average", "mixed") and line.currency_id:
                order = line.order_id
                config = order._find_product_channel_config(
                    line.product_id.product_tmpl_id, order._get_marketplace_channel_from_order())
                if config:
                    rate = config.category_id or config
                    goal = line.currency_id.round(line.marketplace_cost * rate.target_percent / 100)
                badge = _margin_badge(line.currency_id, line.marketplace_profit, goal)
            line.marketplace_goal_known = goal is not None
            line.marketplace_goal_amount = goal or 0.0
            line.marketplace_margin_badge = badge

    def _mkp_lot_unit_cost(self, lot, cache):
        """Costo del lote en moneda de la compañía, incluso tras agotar el inventario."""
        product = self.product_id
        company = self.company_id
        key = (company.id, product.id, lot.id)
        if key in cache:
            return cache[key]
        cost = 0.0
        # Misma relación lote/OC y tratamiento Open Box que en Costos por Lote.
        po = self.env["purchase.order"].sudo().search([
            ("company_id", "=", company.id), ("name", "=", lot.name),
        ], limit=1)
        if po:
            pol, price = product.product_tmpl_id._systore_lot_purchase_cost(product, po)
            if pol and price > 0:
                if pol.product_uom and pol.product_uom != product.uom_id:
                    price = pol.product_uom._compute_price(price, product.uom_id)
                cost = po.currency_id._convert(
                    price, company.currency_id, company,
                    fields.Date.to_date(po.date_order) or fields.Date.today(), round=False)
        if not cost:
            report = self.env["product.po.lot.cost.line"].search([
                ("company_id", "=", company.id), ("product_id", "=", product.id),
                ("lot_id", "=", lot.id), ("is_transit", "=", False), ("price_unit", ">", 0),
            ], limit=1)
            if report:
                cost = (report.currency_id or company.currency_id)._convert(
                    report.price_unit, company.currency_id, company,
                    fields.Date.to_date(report.date_order) or fields.Date.today(), round=False)
        cache[key] = cost
        return cost

    def _mkp_assigned_lots(self):
        """Usar una sola etapa de salida para no duplicar unidades en rutas de varios pasos."""
        moves = self.move_ids.filtered(lambda m: (
            m.state not in ("draft", "cancel") and m.product_id == self.product_id
            and m.company_id == self.company_id and m.location_id.usage != "customer"
            and m.location_dest_id.usage in ("customer", "internal", "transit")))
        outgoing = moves.filtered(lambda m: m.location_dest_id.usage == "customer")
        internal = moves - outgoing
        for stage in (outgoing, internal.filtered(lambda m: not (m.move_dest_ids & internal)),
                      internal.filtered(lambda m: not (m.move_orig_ids & internal))):
            lines = stage.move_line_ids.filtered(
                lambda ml: ml.lot_id and ml.quantity > 0 and ml.product_id == self.product_id)
            if lines:
                return lines
        return self.env["stock.move.line"]

    def _mkp_estimated_cost(self, cache):
        product = self.product_id
        company = self.company_id
        unit = product.uom_id
        qty = self.product_uom._compute_quantity(self.product_uom_qty, unit, round=False)
        remaining, cost = qty, 0.0
        for ml in self._mkp_assigned_lots():
            assigned = min(remaining, ml.product_uom_id._compute_quantity(
                ml.quantity, unit, round=False))
            if assigned <= 0:
                continue
            unit_cost = self._mkp_lot_unit_cost(ml.lot_id, cache)
            if unit_cost <= 0:
                return "missing", 0.0
            cost += assigned * unit_cost
            remaining -= assigned
            if remaining <= 1e-9:
                break
        source = "lot"
        if remaining > 1e-9:
            # El promedio incluye existencias físicas de todos los almacenes de esta compañía.
            average = product.product_tmpl_id.with_company(company).po_lot_cost_avg
            if average <= 0:
                return "missing", 0.0
            source = "mixed" if cost else "average"
            cost += remaining * average
        if cost <= 0:
            return "missing", 0.0
        return source, company.currency_id._convert(
            cost, self.currency_id, company,
            fields.Date.to_date(self.order_id.date_order) or fields.Date.today())

    @api.depends(
        "product_id.type", "marketplace_rate_status", "marketplace_commission", "marketplace_shipping",
        "marketplace_retention", "price_unit", "discount", "product_uom_qty", "product_uom",
        "product_id.product_tmpl_id.po_lot_cost_avg", "order_id.date_order", "company_id",
        "currency_id", "move_ids.state", "move_ids.location_dest_id.usage",
        "move_ids.move_line_ids.lot_id", "move_ids.move_line_ids.quantity",
        "move_ids.move_line_ids.product_uom_id")
    def _compute_mkp_estimate(self):
        cache = {}
        for line in self:
            source = False
            revenue = cost = profit = margin = 0.0
            status = _goods_rate_status(line)
            if status == "missing":
                source = "no_rate"
            elif status == "configured" and line.currency_id:
                revenue = line.currency_id.round(
                    line.price_unit * line.product_uom_qty * (1 - line.discount / 100))
                if revenue <= 0 or line.product_uom_qty <= 0:
                    source = "no_sale"
                else:
                    source, cost = line._mkp_estimated_cost(cache)
                    if source != "missing":
                        charges = (line.marketplace_commission + line.marketplace_retention
                                   + line.marketplace_shipping)
                        profit, margin = _profit(line.currency_id, revenue, cost, charges)
            line.marketplace_cost_source = source
            line.marketplace_revenue = revenue
            line.marketplace_cost = cost
            line.marketplace_profit = profit
            line.marketplace_margin_pct = margin


class SaleOrder(models.Model):
    _inherit = "sale.order"

    marketplace_margin_ready = fields.Boolean(
        compute="_compute_mkp_margin", groups="base.group_user")
    marketplace_cost_total = fields.Monetary(
        "Costo estimado", compute="_compute_mkp_margin", groups="base.group_user")
    marketplace_profit_total = fields.Monetary(
        "Ganancia estimada", compute="_compute_mkp_margin", groups="base.group_user")
    marketplace_margin_pct = fields.Float(
        "Margen estimado (%)", digits=(16, 2), compute="_compute_mkp_margin",
        groups="base.group_user")

    marketplace_margin_badge = fields.Selection(
        _BADGES, string="Rentabilidad", compute="_compute_mkp_badge",
        groups="base.group_user", help=_BADGE_HELP)

    @api.depends("marketplace_margin_ready", "marketplace_profit_total", "currency_id",
                 "order_line.product_id.type", "order_line.marketplace_rate_status",
                 "order_line.marketplace_goal_amount",
                 "order_line.marketplace_goal_known")
    def _compute_mkp_badge(self):
        for order in self:
            badge = "no_reference"
            if order.marketplace_margin_ready:
                lines = order.order_line.filtered(_goods_rate_status)
                goal = (sum(lines.mapped("marketplace_goal_amount"))
                        if all(lines.mapped("marketplace_goal_known")) else None)
                badge = _margin_badge(order.currency_id, order.marketplace_profit_total, goal)
            order.marketplace_margin_badge = badge

    @api.depends("order_line.product_id.type", "order_line.marketplace_rate_status",
                 "order_line.marketplace_cost_source", "order_line.marketplace_revenue",
                 "order_line.marketplace_cost", "order_line.marketplace_profit", "currency_id")
    def _compute_mkp_margin(self):
        for order in self:
            lines = order.order_line.filtered(_goods_rate_status)
            ready = bool(lines) and all(
                line.marketplace_cost_source in ("lot", "average", "mixed") for line in lines)
            revenue = sum(lines.mapped("marketplace_revenue")) if ready else 0.0
            profit = order.currency_id.round(sum(lines.mapped("marketplace_profit"))) if ready else 0.0
            order.marketplace_margin_ready = ready
            order.marketplace_cost_total = sum(lines.mapped("marketplace_cost")) if ready else 0.0
            order.marketplace_profit_total = profit
            order.marketplace_margin_pct = 100 * profit / revenue if revenue else 0.0
