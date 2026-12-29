# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError

from .pricing import suggest_price


class MarketplaceFeeCategory(models.Model):
    _name = "marketplace.fee.category"
    _description = "Categoría de marketplace"
    _order = "name, id"

    name = fields.Char("Categoría", required=True)
    producteca_channel_id = fields.Many2one(
        "producteca.channel", string="Marketplace", required=True, ondelete="restrict")
    commission_percent = fields.Float("Comisión (%)", digits=(16, 2), required=True)
    retention_percent = fields.Float("Retención (%)", digits=(16, 4), required=True)
    shipping_cost = fields.Monetary("Envío por unidad")
    currency_id = fields.Many2one(
        "res.currency", string="Moneda de envío", required=True,
        default=lambda self: self.env.company.currency_id)
    assignment_ids = fields.One2many(
        "product.marketplace.fee.config", "category_id", string="Productos")

    _sql_constraints = [
        ("channel_name_unique", "unique(producteca_channel_id, name)",
         "Ya existe esta categoría en el marketplace."),
        ("valid_rates", "check(commission_percent between 0 and 100 and retention_percent between 0 and 100)",
         "Los porcentajes deben estar entre 0 y 100."),
    ]

    target_percent = fields.Float(
        "Ganancia objetivo (%)", digits=(16, 2), default=0.0,
        help="Porcentaje sobre el costo promedio de lote tras comisión, retención y envío. Con 0 % se cubren los costos.")

    @api.constrains("target_percent")
    def _check_target_percent(self):
        for record in self:
            if record.target_percent < 0:
                raise ValidationError(_("La ganancia objetivo no puede ser negativa."))

    @api.constrains("producteca_channel_id")
    def _check_assigned_channel(self):
        for category in self:
            if any(row.producteca_channel_id != category.producteca_channel_id
                   for row in category.assignment_ids):
                raise ValidationError(_("No puedes cambiar el marketplace de una categoría asignada."))


class MarketplaceCategoryAssignment(models.TransientModel):
    _name = "marketplace.category.assignment"
    _description = "Asignar productos a una categoría de marketplace"

    category_id = fields.Many2one("marketplace.fee.category", required=True, string="Categoría")
    product_ids = fields.Many2many("product.template", required=True, string="Productos")

    def action_assign(self):
        self.ensure_one()
        self.check_access("write")
        category = self.category_id
        category.check_access("write")
        channel = category.producteca_channel_id
        values = []
        for product in self.product_ids:
            configs = product.marketplace_fee_config_ids
            if any(row.producteca_channel_id == channel or row.channel_ref == channel
                   or (row.channel_ref and getattr(row.channel_ref, "channel_id", False) == channel)
                   for row in configs):
                raise ValidationError(_(
                    "%(product)s ya tiene una tarifa para %(channel)s. "
                    "Retíralo de la selección o cambia la categoría en su ficha. No se aplicó el lote.",
                    product=product.display_name, channel=channel.display_name))
            values.append({"product_tmpl_id": product.id, "producteca_channel_id": channel.id,
                           "category_id": category.id})
        if values:
            self.env["product.marketplace.fee.config"].create(values)
        return {"type": "ir.actions.act_window_close"}


class ProductTemplate(models.Model):
    _inherit = "product.template"

    marketplace_fee_config_ids = fields.One2many(
        "product.marketplace.fee.config",
        "product_tmpl_id",
        string="Comisiones por Marketplace",
        help="Configura la comisión (%) y el costo de envío por canal para este producto."
    )


class ProductMarketplaceFeeConfig(models.Model):
    _name = "product.marketplace.fee.config"
    _description = "Configuración de Comisiones por Producto y Marketplace"
    _order = "id desc"

    product_tmpl_id = fields.Many2one(
        "product.template",
        string="Producto",
        required=True,
        ondelete="cascade",
    )

    producteca_channel_id = fields.Many2one(
        "producteca.channel",
        string="Marketplace",
        help="Selecciona el canal de Producteca. Se aplicará tanto si la orden trae el binding como el canal base."
    )

    channel_ref = fields.Reference(
        selection="_get_channel_models",
        string="Marketplace (legacy)",
        required=False,
        help="Compatibilidad: configuración previa que usaba Reference a binding/canal."
    )

    commission_percent = fields.Float(
        string="Comisión (%)",
        digits=(16, 2),
        help="Porcentaje sobre el precio unitario por cantidad, después del descuento."
    )
    shipping_cost = fields.Monetary(
        string="Costo envío por unidad",
        help="Costo fijo de envío por unidad para este marketplace."
    )
    currency_id = fields.Many2one(
        "res.currency",
        string="Moneda",
        default=lambda self: self.env.company.currency_id.id,
        required=True,
        help="Moneda utilizada para el costo de envío."
    )

    category_id = fields.Many2one(
        "marketplace.fee.category", string="Categoría marketplace", ondelete="restrict",
        domain="[('producteca_channel_id', '=', producteca_channel_id)]")
    retention_percent = fields.Float("Retención individual (%)", digits=(16, 4))
    applied_commission = fields.Float("Comisión (%)", compute="_compute_preview", digits=(16, 2))
    applied_retention = fields.Float("Retención (%)", compute="_compute_preview", digits=(16, 4))
    preview_currency_id = fields.Many2one("res.currency", related="product_tmpl_id.currency_id")
    preview_price = fields.Monetary(
        "Precio de venta", currency_field="preview_currency_id", compute="_compute_preview")
    preview_commission = fields.Monetary(
        "Comisión estimada", currency_field="preview_currency_id", compute="_compute_preview")
    preview_retention = fields.Monetary(
        "Retención estimada", currency_field="preview_currency_id", compute="_compute_preview")

    target_percent = fields.Float(
        "Ganancia objetivo (%)", digits=(16, 2), default=0.0,
        help="Porcentaje sobre el costo promedio de lote tras comisión, retención y envío. Con 0 % se cubren los costos.")

    @api.constrains("target_percent")
    def _check_target_percent(self):
        for record in self:
            if record.target_percent < 0:
                raise ValidationError(_("La ganancia objetivo no puede ser negativa."))

    applied_target = fields.Float(
        "Ganancia objetivo (%)", compute="_compute_suggestion", digits=(16, 2))
    average_cost = fields.Monetary(
        "Costo promedio lote", currency_field="preview_currency_id", compute="_compute_suggestion")
    applied_shipping = fields.Monetary(
        "Envío unitario", currency_field="preview_currency_id", compute="_compute_suggestion")
    suggested_price = fields.Monetary(
        "Precio sugerido", currency_field="preview_currency_id", compute="_compute_suggestion",
        help="Precio unitario antes de descuentos, sin añadir impuestos adicionales. No modifica la lista.")
    suggested_profit = fields.Monetary(
        "Ganancia estimada", currency_field="preview_currency_id", compute="_compute_suggestion",
        help="Precio sugerido menos costo por lote, comisión, retención y envío.")
    suggestion_status = fields.Selection(
        [("ok", "Disponible"), ("missing", "Sin costo de lote"),
         ("invalid", "Revisar porcentajes o envío")],
        string="Estado del cálculo", compute="_compute_suggestion")

    @api.depends_context("company")
    @api.depends(
        "product_tmpl_id.po_lot_cost_avg", "product_tmpl_id.company_id", "preview_currency_id",
        "category_id.commission_percent", "category_id.retention_percent",
        "category_id.target_percent", "category_id.shipping_cost",
        "category_id.currency_id", "commission_percent", "retention_percent",
        "target_percent", "shipping_cost", "currency_id")
    def _compute_suggestion(self):
        today = fields.Date.today()
        for row in self:
            product = row.product_tmpl_id
            company = product.company_id or self.env.company
            currency = row.preview_currency_id or company.currency_id
            rate = row.category_id or row
            cost = product.po_lot_cost_avg
            if cost and company.currency_id != currency:
                cost = company.currency_id._convert(cost, currency, company, today, round=False)
            shipping = rate.shipping_cost
            if shipping and rate.currency_id and rate.currency_id != currency:
                shipping = rate.currency_id._convert(shipping, currency, company, today)
            row.average_cost = cost
            row.applied_shipping = shipping
            row.applied_target = rate.target_percent
            status, price, profit = suggest_price(
                cost, shipping, rate.commission_percent, rate.retention_percent,
                rate.target_percent, currency.rounding)
            row.suggestion_status = status
            row.suggested_price = price
            row.suggested_profit = profit

    @api.onchange("producteca_channel_id")
    def _onchange_channel(self):
        if self.category_id and self.category_id.producteca_channel_id != self.producteca_channel_id:
            self.category_id = False

    @api.constrains("category_id", "producteca_channel_id", "retention_percent")
    def _check_category(self):
        for row in self:
            if row.category_id and row.category_id.producteca_channel_id != row.producteca_channel_id:
                raise ValidationError(_("La categoría debe pertenecer al marketplace seleccionado."))
            if not 0 <= row.retention_percent <= 100:
                raise ValidationError(_("La retención debe estar entre 0 y 100 %."))

    @api.depends("category_id.commission_percent", "category_id.retention_percent",
                 "commission_percent", "retention_percent", "product_tmpl_id.list_price",
                 "product_tmpl_id.currency_id")
    def _compute_preview(self):
        for row in self:
            rate = row.category_id or row
            price = row.product_tmpl_id.list_price
            currency = row.preview_currency_id or self.env.company.currency_id
            row.applied_commission = rate.commission_percent
            row.applied_retention = rate.retention_percent
            row.preview_price = price
            row.preview_commission = currency.round(price * rate.commission_percent / 100)
            row.preview_retention = currency.round(price * rate.retention_percent / 100)

    @api.model
    def _get_channel_models(self):
        results = []
        imf = self.env["ir.model.fields"].sudo().search([
            ("model", "=", "sale.order"),
            ("name", "=", "channel_binding_id"),
        ], limit=1)
        if imf and imf.relation:
            im = self.env["ir.model"].sudo().search([("model", "=", imf.relation)], limit=1)
            label = im.name or imf.relation
            results.append((imf.relation, label))
            if imf.relation.endswith(".channel.binding"):
                base_model = imf.relation.replace(".channel.binding", ".channel")
                im_base = self.env["ir.model"].sudo().search([("model", "=", base_model)], limit=1)
                if im_base:
                    results.append((base_model, im_base.name or base_model))
        else:
            imf2 = self.env["ir.model.fields"].sudo().search([
                ("model", "=", "sale.order"),
                ("name", "=", "producteca_channel_binding"),
            ], limit=1)
            if imf2 and imf2.relation:
                im = self.env["ir.model"].sudo().search([("model", "=", imf2.relation)], limit=1)
                label = im.name or imf2.relation
                results.append((imf2.relation, label))
                if imf2.relation.endswith(".channel.binding"):
                    base_model = imf2.relation.replace(".channel.binding", ".channel")
                    im_base = self.env["ir.model"].sudo().search([("model", "=", base_model)], limit=1)
                    if im_base:
                        results.append((base_model, im_base.name or base_model))
        if not results and "sale.channel" in self.env:
            im = self.env["ir.model"].sudo().search([("model", "=", "sale.channel")], limit=1)
            results.append(("sale.channel", im.name or "sale.channel"))
        return results

    def name_get(self):
        res = []
        for rec in self:
            if rec.producteca_channel_id:
                name = rec.producteca_channel_id.display_name
            elif rec.channel_ref:
                name = rec.channel_ref.display_name
            else:
                name = _("(Sin marketplace)")
            res.append((rec.id, name))
        return res

    @api.constrains("product_tmpl_id", "producteca_channel_id", "channel_ref")
    def _check_unique_product_channel(self):
        for rec in self:
            if not rec.producteca_channel_id and not rec.channel_ref:
                raise ValidationError(_("Selecciona un marketplace."))
            domain = [("id", "!=", rec.id), ("product_tmpl_id", "=", rec.product_tmpl_id.id)]
            if rec.producteca_channel_id:
                dup = self.search_count(domain + [("producteca_channel_id", "=", rec.producteca_channel_id.id)])
                if dup:
                    raise ValidationError(_("Ya existe una configuración para este producto y marketplace."))
            elif rec.channel_ref:
                dup = self.search_count(domain + [("channel_ref", "=", "%s,%s" % (rec.channel_ref._name, rec.channel_ref.id))])
                if dup:
                    raise ValidationError(_("Ya existe una configuración para este producto y marketplace."))
