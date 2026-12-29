from odoo import Command, fields
from odoo.tests.common import TransactionCase


class TestLotCost(TransactionCase):
    def test_shared_purchase_cost(self):
        product = self.env['product.product']
        parent = product.create({'name': 'Producto de línea'})
        child = product.create({
            'name': 'Producto abierto', 'systore_product_condition': 'open_box',
            'systore_parent_product_id': parent.id,
        })
        po = self.env['purchase.order'].create({
            'partner_id': self.env.company.partner_id.id,
            'order_line': [Command.create({
                'product_id': parent.id, 'name': parent.name, 'product_qty': 1,
                'product_uom': parent.uom_id.id, 'price_unit': 1000,
                'date_planned': fields.Datetime.now(),
            })],
        })
        lot = self.env['stock.lot'].new({'name': po.name, 'product_id': child.id})
        sales = self.env['systore.sales.cost.line']
        for sku, expected in [(parent, 1000), (child, 850)]:
            line, cost = sku.product_tmpl_id._systore_lot_purchase_cost(sku, po)
            result = sales._systore_purchase_for_lot(sku, lot, po.company_id)
            self.assertEqual(line, po.order_line)
            self.assertEqual(result[1], line)
            self.assertEqual(cost, expected)
            self.assertEqual(result[3], expected)
        po.order_line.write({'price_unit': 1200})
        self.assertEqual(sales._systore_purchase_for_lot(child, lot, po.company_id)[3], 1020)
