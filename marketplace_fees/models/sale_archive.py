from odoo import api, fields, models, _
from odoo.exceptions import UserError
from odoo.addons.collection_control.models.ledger import KEYS


def _is_system_precalculation(row):
    """Sin pagos, devoluciones, promociones ni decisiones de cobranza."""
    if (row.collection_type != "marketplace" or row.calculation_type != "precalculation"
            or row.import_sale_order_id or row.payment_status != "pending"
            or row.paid_amount or row.payment_reference or row.payment_date
            or row.payment_detail_ids or row.return_status != "sale"
            or row.return_request_date or row.return_reference or row.return_quantity
            or row.killer_commission or row.coupon_commission or row.other_commission
            or row.killer_amount or row.coupon_amount):
        return False
    if row.change_origin == "sale_sync":
        return True
    if row.change_origin != "initial" or row.comment:
        return False
    # Las R01 antiguas creadas al abrir Cobranza no tienen la marca automática.
    return row.marketplace_auto_initial or not (row.commission or row.taxes or row.shipping)


def _is_disposable_initial(row):
    return (row.revision_no == 1 and not row.previous_id and row.is_active_revision
            and row.change_origin == "initial" and _is_system_precalculation(row))


def _is_unsettled_folder(folder):
    return (folder.collection_type == "marketplace" and not folder.initialized
            and folder.payment_state == "draft" and not folder.event_ids
            and not folder.payment_ids and not folder.net_expected
            and not any(folder[key] for key in KEYS))


class CollectionOrder(models.Model):
    _inherit = "mkp.collection.order"

    # La FK sigue siendo restrict. Solo se desvincula al archivar un expediente
    # preliminar desde la eliminación autorizada de su venta.
    sale_order_id = fields.Many2one("sale.order", required=False, ondelete="restrict")
    active = fields.Boolean(default=True, readonly=True)
    archived_sale_name = fields.Char("Orden eliminada", readonly=True, copy=False)
    archived_company_id = fields.Many2one("res.company", readonly=True, copy=False, ondelete="restrict")
    archived_currency_id = fields.Many2one("res.currency", readonly=True, copy=False, ondelete="restrict")
    company_id = fields.Many2one(
        "res.company", related=False, compute="_compute_mkp_owner", store=True, readonly=True)
    currency_id = fields.Many2one(
        "res.currency", related=False, compute="_compute_mkp_owner", store=True, readonly=True)

    _sql_constraints = [
        ("mkp_sale_or_archive", """CHECK (
            (sale_order_id IS NOT NULL AND archived_sale_name IS NULL
             AND archived_company_id IS NULL AND archived_currency_id IS NULL)
            OR (sale_order_id IS NULL AND archived_sale_name IS NOT NULL
                AND archived_company_id IS NOT NULL AND archived_currency_id IS NOT NULL
                AND active IS FALSE AND collection_type = 'marketplace' AND initialized IS NOT TRUE
                AND payment_state = 'draft'))""",
         "El expediente requiere una venta o la referencia completa de la venta eliminada."),
    ]

    @api.depends("sale_order_id.company_id", "sale_order_id.currency_id",
                 "archived_company_id", "archived_currency_id")
    def _compute_mkp_owner(self):
        for folder in self:
            folder.company_id = folder.sale_order_id.company_id or folder.archived_company_id
            folder.currency_id = folder.sale_order_id.currency_id or folder.archived_currency_id

    @api.depends("sale_order_id", "archived_sale_name")
    def _compute_display_name(self):
        super()._compute_display_name()
        for folder in self.filtered("archived_sale_name"):
            folder.display_name = _("%s (orden eliminada)", folder.archived_sale_name)


class CollectionHistory(models.Model):
    _inherit = "mkp.collection.line.history"

    archived_sale_name = fields.Char(related="order_id.archived_sale_name", readonly=True)


class SaleOrder(models.Model):
    _inherit = "sale.order"

    @api.ondelete(at_uninstall=False)
    def _unlink_archive_mkp_initial(self):
        # El ORM ya comprobó permisos de eliminación. No ampliar los estados
        # que permite Ventas ni ofrecer un método público para desvincular.
        orders = self.filtered(lambda order: order.state in ("cancel", "draft"))
        if not orders:
            return
        folders = self.env["mkp.collection.order"].sudo().with_context(active_test=False)
        history = self.env["mkp.collection.line.history"].sudo().with_context(active_test=False)
        domain = [("sale_order_id", "in", orders.ids)]
        if not folders.search_count(domain, limit=1):
            return
        self.env.cr.execute(
            "SELECT id FROM sale_order WHERE id IN %s ORDER BY id FOR UPDATE", [tuple(orders.ids)])
        self.env.cr.execute(
            "SELECT id FROM mkp_collection_order WHERE sale_order_id IN %s ORDER BY id FOR UPDATE",
            [tuple(orders.ids)])
        linked = folders.browse([row[0] for row in self.env.cr.fetchall()])
        if not linked:
            return
        self.env.cr.execute(
            "SELECT id FROM mkp_collection_line_history WHERE order_id IN %s ORDER BY id FOR UPDATE",
            [tuple(linked.ids)])
        rows = history.browse([row[0] for row in self.env.cr.fetchall()])
        linked.invalidate_recordset()
        rows.invalidate_recordset()
        by_folder = rows.grouped("order_id")
        for folder in linked:
            sale = folder.sale_order_id
            revisions = by_folder.get(folder, history)
            if sale.state != "cancel":
                raise UserError(_("Cancela la venta %s antes de eliminar su precálculo.", sale.display_name))
            if (not revisions or sale.company_id not in self.env.companies
                    or sale.mkp_collection_type != "marketplace" or not _is_unsettled_folder(folder)
                    or any(not _is_disposable_initial(row) for row in revisions)):
                raise UserError(_(
                    "No se puede eliminar %(order)s. Solo se permiten revisiones iniciales "
                    "automáticas o vacías, sin pagos ni ajustes. Revisa el historial de Cobranza MKP.",
                    order=sale.display_name))

        # Mantener el historial fuera de saldos activos, sin borrar sus datos.
        if rows:
            rows.with_context(mkp_internal_revision=True).write({"is_active_revision": False})
        for folder in linked:
            sale = folder.sale_order_id
            folder.write({
                "active": False,
                "archived_sale_name": sale.name,
                "archived_company_id": sale.company_id.id,
                "archived_currency_id": sale.currency_id.id,
                "sale_order_id": False,
            })
