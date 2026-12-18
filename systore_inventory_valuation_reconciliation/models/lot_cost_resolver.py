from odoo import api, models, _


class SystoreLotPurchaseCostResolver(models.AbstractModel):
    _name = "systore.lot.purchase.cost.resolver"
    _description = "Costo por code de lote/PO y SKU"

    @api.model
    def resolve_many(self, company, product_lot_pairs):
        """Resolve the operational cost for every (product, lot) pair.

        Systore uses the lot name as the purchase order number.  The stable
        audit key is therefore ``lot.name + product.default_code``.  Costs
        always come from the matching purchase line; stock valuation layers
        and manual valuation adjustments are deliberately not used.
        """
        pairs = {
            (product.id, lot.id): (product, lot)
            for product, lot in product_lot_pairs
            if product and lot
        }
        if not pairs:
            return {}

        lot_names = {lot.name for product, lot in pairs.values() if lot.name}
        orders = self.env["purchase.order"].sudo().search([
            ("company_id", "=", company.id),
            ("name", "in", list(lot_names)),
        ])
        order_by_name = {order.name: order for order in orders}
        lines_by_key = {}
        for line in orders.mapped("order_line").filtered(
            lambda line: not line.display_type and line.product_id
        ):
            lines_by_key.setdefault((line.order_id.id, line.product_id.id), line)

        origin_skus = set()
        for product, lot in pairs.values():
            template = product.product_tmpl_id
            if (
                "systore_is_open_box" in template._fields
                and template.systore_is_open_box
                and "systore_open_box_origin_sku" in template._fields
                and template.systore_open_box_origin_sku
            ):
                origin_skus.add(template.systore_open_box_origin_sku.strip())
        origin_products = self.env["product.product"].sudo().with_context(
            active_test=False
        ).search([
            ("default_code", "in", list(origin_skus)),
            ("company_id", "in", [company.id, False]),
        ]) if origin_skus else self.env["product.product"]
        origin_by_sku = {product.default_code: product for product in origin_products}

        result = {}
        for key, (product, lot) in pairs.items():
            sku = product.default_code or ""
            code = "%s%s" % (lot.name or "", sku)
            values = {
                "code": code,
                "purchase_order_id": False,
                "purchase_line_id": False,
                "vendor_id": False,
                "unit_cost": 0.0,
                "state": "no_purchase",
                "note": "",
            }
            if not lot.name:
                values["state"] = "no_lot"
                values["note"] = _("El lote no tiene nombre para identificar la PO.")
                result[key] = values
                continue
            order = order_by_name.get(lot.name)
            if not order:
                values["note"] = _("No se encontró la PO %s indicada por el lote.") % lot.name
                result[key] = values
                continue

            lookup_product = product
            factor = 1.0
            template = product.product_tmpl_id
            if "systore_is_open_box" in template._fields and template.systore_is_open_box:
                origin_sku = (
                    template.systore_open_box_origin_sku or ""
                ).strip() if "systore_open_box_origin_sku" in template._fields else ""
                if origin_sku and origin_by_sku.get(origin_sku):
                    lookup_product = origin_by_sku[origin_sku]
                    factor = 0.85

            line = lines_by_key.get((order.id, lookup_product.id))
            values.update({
                "purchase_order_id": order.id,
                "vendor_id": order.partner_id.id,
            })
            if not line:
                values["state"] = "no_product"
                values["note"] = _("La PO %s no contiene el SKU %s.") % (
                    order.name, lookup_product.default_code or sku
                )
                result[key] = values
                continue

            unit_cost = order._systore_line_cost_mxn(line) * factor
            values.update({
                "purchase_line_id": line.id,
                "unit_cost": unit_cost,
                "state": "ok" if unit_cost else "no_cost",
                "note": "" if unit_cost else _("La línea de compra tiene costo cero."),
            })
            result[key] = values
        return result
