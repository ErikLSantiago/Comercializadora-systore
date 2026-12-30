from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


OPERATOR = "collection_control.group_mkp_collection_operator"


def _untouched(history):
    """Una sincronización de venta no convierte un precálculo vacío en captura real."""
    if not history:
        return True
    if (not history.is_active_revision or history.collection_type != "marketplace"
            or history.order_id.initialized or history.calculation_type != "precalculation"
            or history.return_status != "sale" or history.payment_status != "pending"
            or history.paid_amount or history.payment_reference or history.payment_date
            or history.commission or history.shipping or history.taxes or history.other_commission
            or history.killer_commission or history.killer_amount or history.coupon_amount):
        return False
    while history and history.change_origin == "sale_sync":
        history = history.previous_id
    return bool(history and history.change_origin == "initial"
                and not history.marketplace_auto_initial)


def _proposable(line, history):
    return bool(line and line.order_id.mkp_collection_type == "marketplace"
                and line.marketplace_rate_status == "configured"
                and line.product_uom_qty > 0 and line.price_unit > 0
                and min(line.marketplace_commission, line.marketplace_shipping,
                        line.marketplace_retention) >= 0 and _untouched(history))


def _precalculation_values(line):
    """La comisión se guarda por pieza. Los otros conceptos son totales de la línea."""
    return {
        "commission": line.currency_id.round(line.marketplace_commission / line.product_uom_qty),
        "taxes": line.marketplace_retention,
        "shipping": line.marketplace_shipping,
        "calculation_type": "precalculation",
    }


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    marketplace_history_ids = fields.One2many(
        "mkp.collection.line.history", "sale_line_id", readonly=True,
        string="Revisiones de cobranza", groups=OPERATOR)
    marketplace_amount_origin = fields.Selection(
        [("proposal", "Preliminar"), ("saved", "Precálculo guardado"),
         ("actual", "Marketplace"), ("pending", "Sin tarifa")],
        string="Origen de comisiones", compute="_compute_mkp_collection_amounts",
        compute_sudo=True, groups=OPERATOR)

    @api.depends(
        "marketplace_history_ids.is_active_revision", "order_id.mkp_collection_type",
        "marketplace_rate_status", "marketplace_commission", "marketplace_retention",
        "marketplace_shipping", "product_uom_qty", "price_unit")
    def _compute_mkp_collection_amounts(self):
        super()._compute_mkp_collection_amounts()
        for line in self:
            line.marketplace_amount_origin = False
            if line.order_id.mkp_collection_type != "marketplace":
                continue
            history = line.marketplace_history_ids.filtered("is_active_revision")[:1]
            if _proposable(line, history):
                line.mkp_commission = line.marketplace_commission
                line.mkp_shipping = line.marketplace_shipping
                line.mkp_withholding = line.marketplace_retention
                line.marketplace_amount_origin = "proposal"
            elif history and not _untouched(history):
                line.marketplace_amount_origin = (
                    "actual" if history.calculation_type == "marketplace" else "saved")
            elif line.marketplace_rate_status == "missing":
                line.marketplace_amount_origin = "pending"


class CollectionLineWizard(models.TransientModel):
    _inherit = "mkp.collection.line.wizard"

    marketplace_proposal = fields.Boolean("Propuesta de marketplace", readonly=True)

    @api.model
    def _marketplace_defaults(self, history):
        if not history or not _proposable(history.sale_line_id, history):
            return {}
        line = history.sale_line_id
        if history.quantity != line.product_uom_qty or history.product_id != line.product_id:
            return {}
        return {"marketplace_proposal": True, **_precalculation_values(line)}

    @api.model
    def default_get(self, field_names):
        values = super().default_get(field_names)
        history_id = values.get("history_id") or self.env.context.get("default_history_id")
        if history_id:
            history = self.env["mkp.collection.line.history"].browse(history_id).exists()
            values.update(self._marketplace_defaults(history))
        return values

    @api.onchange("target_sale_line_id")
    def _onchange_target_sale_line_id(self):
        result = super()._onchange_target_sale_line_id()
        self.marketplace_proposal = False
        if not result and self.target_sale_line_id and self.history_id.sale_line_id == self.target_sale_line_id:
            self.update(self._marketplace_defaults(self.history_id))
        return result

    def action_confirm(self):
        self.ensure_one()
        if self.marketplace_proposal:
            if (not self.history_id.is_active_revision
                    or self.history_id.sale_line_id != self.target_sale_line_id
                    or not _untouched(self.history_id)):
                raise ValidationError(_("La cobranza cambió. Vuelve a abrir la línea antes de guardar."))
        return super().action_confirm()
