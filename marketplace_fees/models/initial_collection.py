from odoo import api, fields, models

from .collection import _proposable, _precalculation_values


_QUEUE = "marketplace_fees.initial_collection"


class SaleOrder(models.Model):
    _inherit = "sale.order"

    @api.model_create_multi
    def create(self, vals_list):
        orders = super().create(vals_list)
        orders._queue_marketplace_initial()
        return orders

    def write(self, vals):
        result = super().write(vals)
        if {"producteca_bindings", "producteca_channel_binding", "channel_binding_id"} & vals.keys():
            self._queue_marketplace_initial()
        return result

    def _queue_marketplace_initial(self):
        """Agrupar los eventos de la misma importación antes de confirmar la transacción."""
        if not self:
            return
        callbacks = self.env.cr.precommit
        if _QUEUE not in callbacks.data:
            callbacks.data[_QUEUE] = set()
            # No heredar default_* de Ventas en el expediente ni en el historial.
            orders = self.env["sale.order"].sudo().with_context({})

            @callbacks.add
            def initialize():
                ids = callbacks.data.pop(_QUEUE, set())
                for order in orders.browse(sorted(ids)).exists():
                    if order.state != "cancel" and order.mkp_collection_type == "marketplace":
                        order.with_company(order.company_id)._create_marketplace_initial()

        callbacks.data[_QUEUE].update(self.ids)

    def _create_marketplace_initial(self, only_line_ids=None):
        self.ensure_one()
        channel = self._get_marketplace_channel_from_order()
        if not channel:
            return
        lines = self.order_line.filtered(lambda line: (
            (only_line_ids is None or line.id in only_line_ids)
            and line.product_id and not line.display_type and not line.is_downpayment
            and not line.is_marketplace_fee and _proposable(line, False)))
        if not lines:
            return
        # Serializar la creación del expediente. Para las revisiones seguir el
        # mismo bloqueo del expediente que utiliza collection_control.
        self.env.cr.execute("SELECT id FROM sale_order WHERE id = %s FOR UPDATE", [self.id])
        collections = self.env["mkp.collection.order"]
        history = self.env["mkp.collection.line.history"]
        collection = collections.search([("sale_order_id", "=", self.id)], limit=1)
        if collection:
            if collection.collection_type != "marketplace" or collection.initialized:
                return
            self.env.cr.execute(
                "SELECT id FROM mkp_collection_order WHERE id = %s FOR UPDATE", [collection.id])
        else:
            collection = collections.create({
                "sale_order_id": self.id,
                "collection_type": "marketplace",
                "marketplace": self._mkp_field_as_text("x_studio_canal_de_venta_1").strip()
                               or channel.display_name,
                "marketplace_reference": self._mkp_field_as_text("x_studio_nmero_de_orden_mkp").strip(),
            })

        # Cualquier revisión previa, incluso histórica, importada o en cero,
        # impide crear otra R01 para la misma línea.
        existing = history.search([("sale_line_id", "in", lines.ids)])
        pending = lines - existing.mapped("sale_line_id")
        if not pending:
            return
        values = []
        for line in pending:
            values.append({
                **history._sale_line_values(line),
                **_precalculation_values(line),
                "name": f"{self.name}/L{line.sequence or line.id}/R01",
                "revision_key": f"sale.order.line:{line.id}",
                "revision_no": 1,
                "is_active_revision": True,
                "change_origin": "initial",
                "marketplace_auto_initial": True,
                "order_id": collection.id,
                "sale_line_id": line.id,
                "payment_status": "pending",
                "paid_amount": 0.0,
            })
        history.create(values)
        self.invalidate_recordset(["mkp_collection_event_count"])
        return len(values)


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines.order_id._queue_marketplace_initial()
        return lines

    def write(self, vals):
        result = super().write(vals)
        if {"product_id", "price_unit", "product_uom_qty", "order_id"} & vals.keys():
            self.order_id._queue_marketplace_initial()
        return result


class ProductecaOrder(models.Model):
    _inherit = "producteca.sale_order"

    def write(self, vals):
        result = super().write(vals)
        if {"channel_id", "channel_binding_id"} & vals.keys():
            self.env["sale.order"].sudo().search([
                ("producteca_bindings", "in", self.ids),
            ])._queue_marketplace_initial()
        return result


class CollectionHistory(models.Model):
    _inherit = "mkp.collection.line.history"

    marketplace_auto_initial = fields.Boolean(
        string="Precálculo inicial automático", readonly=True, copy=False)
