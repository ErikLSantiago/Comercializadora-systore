from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    report = api.Environment(cr, SUPERUSER_ID, {})['systore.sales.cost.line']
    last_id = 0
    while True:
        # Batch by order so partial invoices are processed together.
        cr.execute(
            '''SELECT DISTINCT sale_order_id
                 FROM systore_sales_cost_line
                WHERE sale_order_id > %s
                ORDER BY sale_order_id
                LIMIT 200''',
            [last_id],
        )
        order_ids = [row[0] for row in cr.fetchall()]
        if not order_ids:
            break
        report._sync_collection_orders(order_ids)
        report.env.flush_all()
        report.env.invalidate_all(flush=False)
        last_id = order_ids[-1]
    last_id = 0
    while True:
        unlinked = report.search([
            ('id', '>', last_id), ('sale_order_id', '=', False),
        ], order='id', limit=1000)
        if not unlinked:
            break
        report._sync_collection_orders([], extra_rows=unlinked)
        report.env.flush_all()
        report.env.invalidate_all(flush=False)
        last_id = unlinked.ids[-1]
