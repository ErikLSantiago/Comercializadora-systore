from odoo import models, _
from odoo.exceptions import AccessError, UserError

from .collection import OPERATOR, _precalculation_values, _proposable
from .sale_archive import _is_system_precalculation, _is_unsettled_folder


def _eligible_line(line):
    return (line.product_id and not line.display_type and not line.is_downpayment
            and not line.is_marketplace_fee and line.product_uom_qty > 0
            and line.price_unit > 0 and line.discount < 100)


def _refreshable_revision(rows, folder):
    """Aceptar solo la cadena completa de precálculos generados desde Ventas."""
    previous = False
    for number, row in enumerate(sorted(rows, key=lambda r: r.revision_no), start=1):
        if (row.order_id != folder or row.revision_no != number
                or not _is_system_precalculation(row)):
            return False
        if previous:
            if (row.change_origin != "sale_sync" or row.previous_id != previous
                    or previous.is_active_revision):
                return False
        elif row.change_origin != "initial" or row.previous_id:
            return False
        previous = row
    return previous if previous and previous.is_active_revision else False


def _rate_snapshot(line):
    return (line.marketplace_rate_status, line.marketplace_category_name,
            line.marketplace_percent, line.marketplace_retention_percent,
            line.marketplace_shipping_unit, line.marketplace_commission,
            line.marketplace_retention, line.marketplace_shipping)


def _refresh_result(updated, missing, skipped):
    return {
        "type": "ir.actions.client", "tag": "display_notification",
        "params": {
            "title": _("Actualizar comisiones"),
            "message": _(
                "Líneas actualizadas: %(updated)s. Sin tarifa: %(missing)s. "
                "Sin cambios o protegidas: %(skipped)s.",
                updated=updated, missing=", ".join(missing) or "0", skipped=skipped),
            "type": "warning" if missing or not updated else "success",
            "sticky": bool(missing),
            "next": {"type": "ir.actions.client", "tag": "reload"},
        },
    }


class SaleOrder(models.Model):
    _inherit = "sale.order"

    def action_refresh_marketplace_fees(self):
        self.ensure_one()
        if not self.env.user.has_group(OPERATOR):
            raise AccessError(_("Se requiere el permiso Operador de Cobranza MKP."))
        self.check_access("write")
        if self.company_id not in self.env.companies:
            raise AccessError(_("La compañía de la venta no está activa."))
        if self.state == "cancel" or self.mkp_collection_type != "marketplace":
            raise UserError(_("Selecciona una venta de marketplace que no esté cancelada."))
        return self.with_company(self.company_id)._refresh_marketplace_fees()

    def _refresh_marketplace_fees(self):
        self.env.cr.execute("SELECT id FROM sale_order WHERE id = %s FOR UPDATE", [self.id])
        channel = self._get_marketplace_channel_from_order()
        if not channel:
            raise UserError(_("Asigna el canal de Producteca a esta venta antes de actualizar."))
        lines = self.order_line.filtered(_eligible_line)
        if not lines:
            raise UserError(_("Esta venta no tiene productos con importe positivo."))
        lines.check_access("write")

        # El mismo orden de bloqueos que la creación automática del expediente.
        folder = self.env["mkp.collection.order"].sudo().with_context(active_test=False).search(
            [("sale_order_id", "=", self.id)], limit=1)
        if folder:
            self.env.cr.execute(
                "SELECT id FROM mkp_collection_order WHERE id = %s FOR UPDATE", [folder.id])
            folder.invalidate_recordset()
            if not folder.active or not _is_unsettled_folder(folder):
                raise UserError(_("El expediente ya tiene movimientos o está cerrado. "
                                  "No se cambiaron las comisiones."))

        updated = 0
        missing = []
        pending = []
        for line in lines:
            rows = line.sudo().with_context(active_test=False).marketplace_history_ids
            history = _refreshable_revision(rows, folder)
            if rows and not history:
                continue
            if not self._find_product_channel_config(line.product_id.product_tmpl_id, channel):
                # Si quitaron la tarifa, conservar los últimos importes conocidos.
                missing.append(line.product_id.default_code or line.product_id.display_name)
                continue

            before = _rate_snapshot(line)
            # El botón es la única actualización explícita de la tarifa guardada.
            for name in ("marketplace_rate_status", "marketplace_commission"):
                line.env.add_to_compute(line._fields[name], line)
                line._recompute_recordset([name])
            line.modified(["marketplace_rate_status", "marketplace_commission",
                           "marketplace_retention", "marketplace_shipping"])
            if not _proposable(line, False):
                continue
            if not history:
                pending.append(line.id)
                continue

            values = _precalculation_values(line)
            if not any(line.currency_id.compare_amounts(history[key], values[key])
                       for key in ("commission", "taxes", "shipping")):
                updated += int(before != _rate_snapshot(line))
                continue
            history.with_env(self.env).with_context({}).with_company(self.company_id)._create_revision(
                values, base_values=history._sale_line_values(line), change_origin="sale_sync",
                comment=_("Precálculo actualizado con las tarifas vigentes de Ventas."))
            updated += 1
        if pending:
            order = self.sudo().with_context({}).with_company(self.company_id)
            updated += order._create_marketplace_initial(set(pending)) or 0
        return _refresh_result(updated, missing, len(lines) - updated - len(missing))
