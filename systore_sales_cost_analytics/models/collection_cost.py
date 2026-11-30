from collections import defaultdict

from odoo import api, models


LINE_AMOUNTS = {
    'commission_amount': 'commission_total',
    'other_commission_amount': 'other_commission_total',
    'killer_commission_amount': 'killer_commission_total',
    'coupon_commission_amount': 'coupon_commission',
    'coupon_amount': 'coupon_amount',
    'killer_amount': 'killer_amount',
    'collection_tax_amount': 'taxes',
    'collection_shipping_amount': 'shipping',
}
LEGACY_AMOUNTS = {
    **LINE_AMOUNTS,
    'commission_amount': 'commission',
    'other_commission_amount': 'other',
    'killer_commission_amount': 'killer_commission',
    'collection_tax_amount': 'withholding',
}
COLLECTION_AMOUNTS = (*LINE_AMOUNTS, 'wholesale_expense_amount')


def allocated_amount(total, start, end, convert):
    """Round cumulative amounts so splitting an invoice preserves the total."""
    return convert(total * end) - convert(total * start)


class SystoreSalesCostCollection(models.Model):
    _inherit = 'systore.sales.cost.line'
    _collection_amount_fields = COLLECTION_AMOUNTS

    def _collection_sale_line(self, order, candidates):
        self.ensure_one()
        if self.company_id != order.company_id:
            return candidates[:0]

        stock_line = self.stock_move_line_id.move_id.sale_line_id
        invoice_lines = self.invoice_line_id.sale_line_ids.filtered(
            lambda line: line.product_id == self.product_id
        )
        if stock_line:
            if stock_line in candidates and stock_line.product_id == self.product_id:
                return stock_line
            return candidates[:0]
        if invoice_lines:
            if len(invoice_lines) == 1 and invoice_lines in candidates:
                return invoice_lines
            return candidates[:0]

        references = {part.strip().casefold() for part in
                      (self.invoice_origin or '').split(',')}
        references.add((self.order_base or '').strip().casefold())
        if order.name.strip().casefold() not in references:
            return candidates[:0]
        matching_lines = candidates.filtered(lambda line: line.product_id == self.product_id)
        return matching_lines if len(matching_lines) == 1 else candidates[:0]

    def _collection_invoice_shares(self, linked_rows):
        """Use invoiced quantities even when some or all stock lots are unavailable."""
        by_invoice_line = defaultdict(list)
        for row, sale_line in linked_rows:
            by_invoice_line[row.invoice_line_id].append((row, sale_line))

        for invoice_line, entries in by_invoice_line.items():
            product = invoice_line.product_id
            product_uom = product.uom_id
            invoice_uom = invoice_line.product_uom_id or product_uom
            if invoice_uom.category_id != product_uom.category_id:
                continue
            invoiced = invoice_uom._compute_quantity(
                abs(invoice_line.quantity), product_uom, round=False
            )
            matched = sum(abs(row.matched_quantity) for row, _line in entries)
            native_lines = invoice_line.sale_line_ids.filtered(
                lambda line: line.product_id == product
            )
            single_line = len({line.id for _row, line in entries}) == 1 and len(native_lines) <= 1
            for row, line in entries:
                if row.matched_quantity and matched:
                    basis = invoiced if single_line else min(invoiced, matched)
                    quantity = abs(row.matched_quantity) * (basis / matched)
                elif not matched and len(entries) == 1:
                    quantity = invoiced
                else:
                    quantity = 0.0
                if line.product_uom.category_id == product_uom.category_id:
                    yield row, line, product_uom._compute_quantity(
                        quantity, line.product_uom, round=False
                    )

    @api.model
    def _sync_collection_orders(self, order_ids, extra_rows=None):
        """Refresh report rows together for each order, independently of the dashboard filters."""
        report = self.sudo()
        rows = report.search([('sale_order_id', 'in', sorted(set(order_ids)))],
                             order='invoice_date, invoice_id, invoice_line_id, id')
        # Also reset unlinked rows on upgrade or rebuild, including old commission snapshots.
        if extra_rows:
            rows |= extra_rows.sudo()
        if not rows:
            return

        orders = rows.sale_order_id
        batches = defaultdict(list)
        for row in rows:
            batches[row.sale_order_id.id].append(row)

        histories = self.env['mkp.collection.line.history'].sudo().search([
            ('sale_order_id', 'in', orders.ids),
            ('collection_type', '=', 'marketplace'),
            ('is_active_revision', '=', True),
            ('sale_line_id', '!=', False),
        ], order='revision_no desc, id desc')
        active = {}
        active_orders = set()
        for history in histories:
            active.setdefault((history.sale_order_id.id, history.sale_line_id.id), history)
            active_orders.add(history.sale_order_id.id)

        legacy = {entry.sale_order_id.id: entry for entry in
                  self.env['mkp.collection.order'].sudo().search([
                      ('sale_order_id', 'in', orders.ids),
                      ('sale_order_id', 'not in', sorted(active_orders)),
                      ('collection_type', '=', 'marketplace'),
                      ('initialized', '=', True),
                  ])}

        amounts_by_row = {}
        for order in orders.sorted('id'):
            candidates = order.order_line.filtered(lambda line: line.product_id and not line.display_type)
            subtotal = sum(max(line.price_subtotal, 0.0) for line in candidates)
            linked_rows = []
            for row in batches[order.id]:
                if (row.analytic_role != 'sale' or row.invoice_id.move_type != 'out_invoice'
                        or row.invoice_id.state != 'posted' or not row.invoice_line_id):
                    continue
                line = row._collection_sale_line(order, candidates)
                if line:
                    linked_rows.append((row, line))

            previous_by_line = defaultdict(float)
            previous_by_order = 0.0
            for row, line, quantity in report._collection_invoice_shares(linked_rows):
                history = active.get((order.id, line.id))
                denominator = abs(history.quantity if history else line.product_uom_qty)
                if not denominator or not quantity:
                    continue

                start = previous_by_line[line.id]
                end = min(1.0, start + quantity / denominator)
                previous_by_line[line.id] = end
                company = row.company_id
                currency = order.currency_id
                date = row.invoice_date or row.invoice_id.date

                def convert(amount):
                    return currency._convert(amount, company.currency_id, company, date)

                if order.mkp_collection_type == 'wholesale':
                    values = {'wholesale_expense_amount': order.mkp_wholesale_general_expense}
                    status = 'wholesale'
                elif history and history.company_id == company:
                    values = {key: history[field] for key, field in LINE_AMOUNTS.items()}
                    status = 'linked'
                elif order.id in legacy:
                    values = {key: legacy[order.id][field] for key, field in LEGACY_AMOUNTS.items()}
                    status = 'legacy'
                else:
                    continue

                if status in ('wholesale', 'legacy'):
                    weight = max(line.price_subtotal, 0.0) / subtotal if subtotal else 1.0 / len(candidates)
                    start, end = previous_by_order, min(1.0, previous_by_order + (end - start) * weight)
                    previous_by_order = end
                amounts_by_row[row.id] = {
                    **{key: allocated_amount(value, start, end, convert) for key, value in values.items()},
                    'commission_status': status,
                }

        # Stable update order reduces contention between simultaneous revisions.
        unchanged = {key: 0.0 for key in COLLECTION_AMOUNTS}
        for row in rows.sorted('id'):
            default_status = ('return' if row.analytic_role == 'transit_return'
                              or row.invoice_id.move_type != 'out_invoice' else 'missing')
            values = {**unchanged, 'commission_status': default_status, **amounts_by_row.get(row.id, {})}
            changes = {key: value for key, value in values.items()
                       if row[key] != value and (key == 'commission_status'
                                                 or row.company_currency_id.compare_amounts(row[key], value))}
            if changes:
                row.with_context(import_file=False).write(changes)


class CollectionLineHistory(models.Model):
    _inherit = 'mkp.collection.line.history'

    @api.model_create_multi
    def create(self, vals_list):
        histories = super().create(vals_list)
        if self.env.su:
            self.env['systore.sales.cost.line']._sync_collection_orders(histories.sale_order_id.ids)
        return histories


class CollectionOrder(models.Model):
    _inherit = 'mkp.collection.order'

    def write(self, vals):
        result = super().write(vals)
        if set(vals).intersection({'initialized', 'collection_type', *LEGACY_AMOUNTS.values()}):
            self.env['systore.sales.cost.line']._sync_collection_orders(self.sudo().sale_order_id.ids)
        return result


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def write(self, vals):
        result = super().write(vals)
        if {'mkp_collection_type', 'mkp_wholesale_general_expense', 'order_line'}.intersection(vals):
            self.env['systore.sales.cost.line']._sync_collection_orders(self.ids)
        return result

