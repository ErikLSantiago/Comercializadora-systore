from collections import defaultdict
from datetime import datetime, time, timedelta

import pytz

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError


class SystoreInventoryValuationDashboard(models.AbstractModel):
    _name = "systore.inventory.valuation.dashboard"
    _description = "Servicio de conciliación de inventario por lote"

    @api.model
    def _check_access(self):
        if not (
            self.env.user.has_group(
                "systore_inventory_valuation_reconciliation.group_inventory_valuation_user"
            )
            or self.env.user.has_group("base.group_system")
        ):
            raise AccessError(_("No tienes acceso a Conciliación de inventario."))

    @api.model
    def _period(self, filters=None):
        filters = filters or {}
        today = fields.Date.context_today(self)
        first_this_month = today.replace(day=1)
        default_to = first_this_month - timedelta(days=1)
        default_from = default_to.replace(day=1)
        date_from = fields.Date.to_date(filters.get("date_from")) or default_from
        date_to = fields.Date.to_date(filters.get("date_to")) or default_to
        if date_from > date_to:
            raise UserError(_("La fecha inicial no puede ser posterior a la fecha final."))

        timezone = pytz.timezone(self.env.user.tz or "UTC")
        local_start = timezone.localize(datetime.combine(date_from, time.min))
        local_end = timezone.localize(datetime.combine(date_to + timedelta(days=1), time.min))
        utc_start = local_start.astimezone(pytz.UTC).replace(tzinfo=None)
        utc_end = local_end.astimezone(pytz.UTC).replace(tzinfo=None)
        return {
            "date_from": date_from,
            "date_to": date_to,
            "utc_start": fields.Datetime.to_string(utc_start),
            "utc_end": fields.Datetime.to_string(utc_end),
        }
    @api.model
    def _warehouses_and_locations(self, company, warehouse_ids=None):
        Warehouse = self.env["stock.warehouse"].sudo()
        all_warehouses = Warehouse.search([("company_id", "=", company.id)])
        selected = all_warehouses
        if warehouse_ids:
            selected = all_warehouses.filtered(lambda wh: wh.id in set(warehouse_ids))
        if not selected:
            raise UserError(_("Selecciona al menos un almacén de la compañía."))

        location_to_warehouse = {}
        for warehouse in all_warehouses:
            locations = self.env["stock.location"].sudo().search([
                ("id", "child_of", warehouse.view_location_id.id),
                ("usage", "=", "internal"),
                ("company_id", "in", [company.id, False]),
            ])
            for location in locations:
                location_to_warehouse.setdefault(location.id, warehouse.id)
        selected_location_ids = {
            location_id
            for location_id, warehouse_id in location_to_warehouse.items()
            if warehouse_id in selected.ids
        }
        return all_warehouses, selected, location_to_warehouse, selected_location_ids

    @api.model
    def _ml_qty(self, move_line):
        if "quantity_product_uom" in move_line._fields:
            return move_line.quantity_product_uom or 0.0
        quantity = getattr(move_line, "quantity", 0.0) or 0.0
        if (
            move_line.product_uom_id
            and move_line.product_id.uom_id
            and move_line.product_uom_id != move_line.product_id.uom_id
        ):
            return move_line.product_uom_id._compute_quantity(
                quantity, move_line.product_id.uom_id
            )
        return quantity

    @api.model
    def _movement_type(self, move_line, source_in, destination_in):
        source_usage = move_line.location_id.usage
        destination_usage = move_line.location_dest_id.usage
        if source_in and destination_in:
            return "internal_transfer"
        if destination_in:
            if source_usage == "supplier":
                return "vendor_entry"
            if source_usage == "customer":
                return "customer_return"
            if source_usage == "internal":
                return "transfer_in"
            return "other_entry"
        if source_in:
            if destination_usage == "customer":
                return "customer_exit"
            if destination_usage == "supplier":
                return "vendor_return"
            if destination_usage == "internal":
                return "transfer_out"
            return "other_exit"
        return False

    @api.model
    def _movement_lines(self, company, period, selected_location_ids):
        if not selected_location_ids:
            return self.env["stock.move.line"]
        return self.env["stock.move.line"].sudo().search([
            ("company_id", "=", company.id),
            ("state", "=", "done"),
            ("date", ">=", period["utc_start"]),
            ("date", "<", period["utc_end"]),
            ("product_id", "!=", False),
            "|",
            ("location_id", "in", list(selected_location_ids)),
            ("location_dest_id", "in", list(selected_location_ids)),
        ], order="date,id")

    @api.model
    def _position_at(self, company, cutoff, selected_location_ids):
        position = defaultdict(float)
        if not selected_location_ids:
            return position
        move_lines = self.env["stock.move.line"].sudo().search([
            ("company_id", "=", company.id),
            ("state", "=", "done"),
            ("date", "<", cutoff),
            ("product_id", "!=", False),
            "|",
            ("location_id", "in", list(selected_location_ids)),
            ("location_dest_id", "in", list(selected_location_ids)),
        ])
        for move_line in move_lines:
            quantity = self._ml_qty(move_line)
            lot_id = move_line.lot_id.id or False
            if move_line.location_dest_id.id in selected_location_ids:
                position[(move_line.product_id.id, lot_id)] += quantity
            if move_line.location_id.id in selected_location_ids:
                position[(move_line.product_id.id, lot_id)] -= quantity
        return position

    @api.model
    def _cost_map(self, company, products, lots):
        lot_by_id = {lot.id: lot for lot in lots}
        pairs = [
            (product, lot_by_id.get(lot_id))
            for product, lot_id in products
            if lot_id and lot_by_id.get(lot_id)
        ]
        return self.env["systore.lot.purchase.cost.resolver"].resolve_many(
            company, pairs
        )

    @api.model
    def _missing_cost(self, product, lot):
        sku = product.default_code or ""
        return {
            "code": "%s%s" % ((lot.name if lot else ""), sku),
            "purchase_order_id": False,
            "purchase_line_id": False,
            "vendor_id": False,
            "unit_cost": 0.0,
            "state": "no_lot" if not lot else "no_purchase",
            "note": _("Movimiento sin lote/PO.") if not lot else _("No se encontró el costo de compra."),
        }

    @api.model
    def _build(self, filters=None, detail_types=None):
        self._check_access()
        filters = filters or {}
        company = self.env.company
        period = self._period(filters)
        warehouse_ids = [int(value) for value in filters.get("warehouse_ids", []) if value]
        all_warehouses, selected, location_to_wh, selected_locations = (
            self._warehouses_and_locations(company, warehouse_ids)
        )
        movements = self._movement_lines(company, period, selected_locations)
        opening = self._position_at(company, period["utc_start"], selected_locations)
        closing = self._position_at(company, period["utc_end"], selected_locations)

        product_ids = {
            product_id for product_id, lot_id in set(opening) | set(closing)
        } | set(movements.mapped("product_id").ids)
        lot_ids = {
            lot_id for product_id, lot_id in set(opening) | set(closing) if lot_id
        } | set(movements.mapped("lot_id").ids)
        products = {product.id: product for product in self.env["product.product"].sudo().browse(product_ids)}
        lots = {lot.id: lot for lot in self.env["stock.lot"].sudo().browse(lot_ids)}
        pair_records = {
            (product_id, lot_id): (products[product_id], lots.get(lot_id))
            for product_id, lot_id in set(opening) | set(closing) | {
                (line.product_id.id, line.lot_id.id or False) for line in movements
            }
            if product_id in products
        }
        cost_map = self.env["systore.lot.purchase.cost.resolver"].resolve_many(
            company,
            [(product, lot) for product, lot in pair_records.values() if lot],
        )

        def cost_values(product_id, lot_id):
            product, lot = pair_records[(product_id, lot_id)]
            return cost_map.get(
                (product_id, lot_id), self._missing_cost(product, lot)
            )

        detail_types = set(detail_types or [])
        details = []
        issue_keys = set()

        customer_exit_lines = movements.filtered(lambda line: (
            line.location_id.id in selected_locations
            and line.location_dest_id.usage == "customer"
        ))
        analytics = self.env["systore.sales.cost.line"].sudo().search([
            ("company_id", "=", company.id),
            ("stock_move_line_id", "in", customer_exit_lines.ids),
            ("physical_move_type", "=", "sale"),
            ("analytic_role", "=", "sale"),
        ]) if customer_exit_lines else self.env["systore.sales.cost.line"]
        analytics_by_move_line = defaultdict(lambda: self.env["systore.sales.cost.line"])
        for analytic in analytics:
            analytics_by_move_line[analytic.stock_move_line_id.id] |= analytic

        def snapshot_total(position, movement_type, cutoff_date):
            total = 0.0
            for (product_id, lot_id), quantity in position.items():
                if abs(quantity) <= 1e-9:
                    continue
                cost = cost_values(product_id, lot_id)
                value = quantity * cost["unit_cost"]
                total += value
                if cost["state"] != "ok":
                    issue_keys.add((product_id, lot_id, cost["state"]))
                if movement_type in detail_types:
                    product, lot = pair_records[(product_id, lot_id)]
                    details.append({
                        "company_id": company.id,
                        "movement_type": movement_type,
                        "movement_date": cutoff_date,
                        "product_id": product_id,
                        "sku": product.default_code or "",
                        "lot_id": lot_id or False,
                        "code": cost["code"],
                        "quantity": quantity,
                        "unit_cost": cost["unit_cost"],
                        "total_value": value,
                        "recognition_state": cost["state"],
                        "note": cost["note"],
                        "purchase_order_id": cost["purchase_order_id"],
                        "purchase_line_id": cost["purchase_line_id"],
                        "vendor_id": cost["vendor_id"],
                        "billing_state": "not_applicable",
                    })
            return total

        totals = defaultdict(float)
        quantities = defaultdict(float)
        counts = defaultdict(int)
        warehouse_rows = defaultdict(lambda: defaultdict(float))
        product_rows = defaultdict(lambda: defaultdict(float))
        opening_total = snapshot_total(opening, "opening", period["utc_start"])
        closing_total = snapshot_total(closing, "closing", period["utc_end"])

        for move_line in movements:
            source_wh = location_to_wh.get(move_line.location_id.id)
            destination_wh = location_to_wh.get(move_line.location_dest_id.id)
            source_in = move_line.location_id.id in selected_locations
            destination_in = move_line.location_dest_id.id in selected_locations
            movement_type = self._movement_type(move_line, source_in, destination_in)
            if not movement_type:
                continue
            quantity = self._ml_qty(move_line)
            cost = cost_values(move_line.product_id.id, move_line.lot_id.id or False)
            value = quantity * cost["unit_cost"]
            billing_state = "not_applicable"
            invoiced_quantity = 0.0
            unbilled_quantity = 0.0
            invoice = self.env["account.move"]
            sale_order = self.env["sale.order"]
            if movement_type == "customer_exit":
                matched_analytics = analytics_by_move_line[move_line.id]
                invoiced_quantity = min(
                    sum(abs(line.matched_quantity or 0.0) for line in matched_analytics),
                    quantity,
                )
                unbilled_quantity = max(quantity - invoiced_quantity, 0.0)
                if invoiced_quantity and unbilled_quantity:
                    billing_state = "partial"
                elif invoiced_quantity:
                    billing_state = "invoiced"
                else:
                    billing_state = "unbilled"
                invoice = matched_analytics[:1].invoice_id
                sale_order = matched_analytics[:1].sale_order_id
                totals["customer_exit_invoiced"] += invoiced_quantity * cost["unit_cost"]
                totals["customer_exit_unbilled"] += unbilled_quantity * cost["unit_cost"]
                quantities["customer_exit_invoiced"] += invoiced_quantity
                quantities["customer_exit_unbilled"] += unbilled_quantity
            if movement_type != "internal_transfer":
                totals[movement_type] += value
                quantities[movement_type] += quantity
                counts[movement_type] += 1
            if cost["state"] != "ok":
                issue_keys.add((move_line.product_id.id, move_line.lot_id.id or False, cost["state"]))

            relevant_wh = destination_wh if destination_in else source_wh
            if relevant_wh and movement_type != "internal_transfer":
                warehouse_rows[relevant_wh][movement_type] += value
            product_rows[move_line.product_id.id][movement_type] += value

            if movement_type in detail_types:
                details.append({
                    "company_id": company.id,
                    "movement_type": movement_type,
                    "movement_date": move_line.date,
                    "warehouse_id": relevant_wh,
                    "source_warehouse_id": source_wh,
                    "destination_warehouse_id": destination_wh,
                    "location_id": move_line.location_id.id,
                    "location_dest_id": move_line.location_dest_id.id,
                    "product_id": move_line.product_id.id,
                    "sku": move_line.product_id.default_code or "",
                    "lot_id": move_line.lot_id.id or False,
                    "code": cost["code"],
                    "quantity": quantity,
                    "unit_cost": cost["unit_cost"],
                    "total_value": value,
                    "billing_state": billing_state,
                    "invoiced_quantity": invoiced_quantity,
                    "unbilled_quantity": unbilled_quantity,
                    "invoiced_cost": invoiced_quantity * cost["unit_cost"],
                    "unbilled_cost": unbilled_quantity * cost["unit_cost"],
                    "sale_order_id": sale_order.id or False,
                    "invoice_id": invoice.id or False,
                    "recognition_state": cost["state"],
                    "note": cost["note"],
                    "purchase_order_id": cost["purchase_order_id"],
                    "purchase_line_id": cost["purchase_line_id"],
                    "vendor_id": cost["vendor_id"],
                    "stock_move_line_id": move_line.id,
                    "picking_id": move_line.picking_id.id or False,
                })

        positive_types = ("vendor_entry", "customer_return", "transfer_in", "other_entry")
        negative_types = ("customer_exit", "vendor_return", "transfer_out", "other_exit")
        calculated_closing = (
            opening_total
            + sum(totals[key] for key in positive_types)
            - sum(totals[key] for key in negative_types)
        )

        warehouse_names = {warehouse.id: warehouse.display_name for warehouse in all_warehouses}
        warehouse_breakdown = []
        for warehouse in selected:
            row = warehouse_rows[warehouse.id]
            warehouse_breakdown.append({
                "id": warehouse.id,
                "name": warehouse.display_name,
                "entries": row["vendor_entry"],
                "outputs": row["customer_exit"],
                "returns": row["customer_return"],
                "vendor_returns": row["vendor_return"],
                "other_net": row["transfer_in"] + row["other_entry"] - row["transfer_out"] - row["other_exit"],
            })

        product_breakdown = []
        for product_id, row in product_rows.items():
            product = products[product_id]
            product_breakdown.append({
                "id": product_id,
                "name": "[%s] %s" % (product.default_code, product.display_name) if product.default_code else product.display_name,
                "entries": row["vendor_entry"],
                "outputs": row["customer_exit"],
                "net": sum(row[key] for key in positive_types) - sum(row[key] for key in negative_types),
            })
        product_breakdown.sort(key=lambda row: abs(row["entries"]) + abs(row["outputs"]), reverse=True)

        return {
            "currency": company.currency_id.name,
            "applied_filters": {
                "date_from": fields.Date.to_string(period["date_from"]),
                "date_to": fields.Date.to_string(period["date_to"]),
                "warehouse_ids": selected.ids,
            },
            "filters": {
                "warehouses": [
                    {"id": warehouse.id, "name": warehouse.display_name}
                    for warehouse in all_warehouses
                ],
            },
            "kpis": {
                "opening": opening_total,
                "vendor_entries": totals["vendor_entry"],
                "vendor_entries_net": totals["vendor_entry"] - totals["vendor_return"],
                "customer_outputs": totals["customer_exit"],
                "customer_outputs_invoiced": totals["customer_exit_invoiced"],
                "customer_outputs_unbilled": totals["customer_exit_unbilled"],
                "customer_outputs_net": totals["customer_exit"] - totals["customer_return"],
                "closing": closing_total,
                "calculated_closing": calculated_closing,
                "difference": closing_total - calculated_closing,
                "customer_returns": totals["customer_return"],
                "vendor_returns": totals["vendor_return"],
                "transfer_in": totals["transfer_in"],
                "transfer_out": totals["transfer_out"],
                "other_entries": totals["other_entry"],
                "other_outputs": totals["other_exit"],
                "unrecognized": len(issue_keys),
            },
            "quantities": dict(quantities),
            "counts": dict(counts),
            "warehouse_breakdown": warehouse_breakdown,
            "product_breakdown": product_breakdown[:20],
            "details": details,
        }

    @api.model
    def get_dashboard_data(self, filters=None):
        result = self._build(filters)
        result.pop("details", None)
        return result

    @api.model
    def action_open_details(self, filters=None, movement_types=None, billing_states=None):
        movement_types = movement_types or []
        valid_types = dict(
            self.env["systore.inventory.valuation.line"]._fields[
                "movement_type"
            ]._description_selection(self.env)
        )
        movement_types = [value for value in movement_types if value in valid_types]
        if not movement_types:
            raise UserError(_("Selecciona al menos un tipo de movimiento."))
        valid_billing_states = dict(
            self.env["systore.inventory.valuation.line"]._fields[
                "billing_state"
            ]._description_selection(self.env)
        )
        billing_states = [
            value for value in (billing_states or []) if value in valid_billing_states
        ]
        result = self._build(filters, detail_types=movement_types)
        ReportLine = self.env["systore.inventory.valuation.line"].sudo()
        ReportLine.search([
            ("create_uid", "=", self.env.user.id),
            ("company_id", "=", self.env.company.id),
        ]).unlink()
        for start in range(0, len(result["details"]), 1000):
            ReportLine.with_user(self.env.user).create(result["details"][start:start + 1000])
        domain = [
            ("create_uid", "=", self.env.user.id),
            ("company_id", "=", self.env.company.id),
            ("movement_type", "in", movement_types),
        ]
        if billing_states:
            domain.append(("billing_state", "in", billing_states))
        return {
            "type": "ir.actions.act_window",
            "name": _("Detalle de conciliación de inventario"),
            "res_model": "systore.inventory.valuation.line",
            "view_mode": "list,pivot,graph,form",
            "domain": domain,
            "context": {"create": False, "edit": False, "delete": False},
            "target": "current",
        }
