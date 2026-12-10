from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestProductUPCFamily(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.parent = cls.env['product.product'].create({
            'name': 'Teléfono Línea',
            'barcode': '750000000001',
            'systore_product_condition': 'line',
        })
        cls.open_box = cls.env['product.product'].create({
            'name': 'Teléfono Abierto',
            'barcode': '750000000002',
            'systore_product_condition': 'open_box',
            'systore_parent_product_id': cls.parent.id,
        })
        cls.refurbished = cls.env['product.product'].create({
            'name': 'Teléfono Reacondicionado',
            'barcode': '750000000003',
            'systore_product_condition': 'refurbished',
            'systore_parent_product_id': cls.parent.id,
        })
        cls.env['product.barcode.multi'].create({
            'name': '750000000011',
            'product_id': cls.parent.id,
        })
        cls.env['product.barcode.multi'].create({
            'name': '750000000012',
            'product_id': cls.open_box.id,
        })

    def test_child_accepts_own_and_parent_codes(self):
        self.assertTrue(self.open_box._systore_matches_upc('750000000001'))
        self.assertTrue(self.open_box._systore_matches_upc('750000000011'))
        self.assertTrue(self.open_box._systore_matches_upc('750000000002'))

    def test_family_accepts_sibling_primary_and_additional_codes(self):
        self.assertTrue(self.open_box._systore_matches_upc('750000000003'))
        self.assertTrue(self.refurbished._systore_matches_upc('750000000012'))

    def test_parent_accepts_child_codes(self):
        self.assertTrue(self.parent._systore_matches_upc('750000000002'))
        self.assertTrue(self.parent._systore_matches_upc('750000000012'))

    def test_product_search_by_upc_returns_the_whole_family(self):
        products = self.env['product.product'].search([
            ('systore_variant_family_barcode_search', '=', '750000000012'),
        ])
        self.assertEqual(
            set(products.ids),
            set((self.parent | self.open_box | self.refurbished).ids),
        )

        template_ids = self.env['product.template'].search([
            ('systore_family_barcode_search', '=', '750000000011'),
        ]).ids
        self.assertEqual(
            set(template_ids),
            set((self.parent | self.open_box | self.refurbished).product_tmpl_id.ids),
        )

    def test_name_search_by_upc_returns_the_whole_family(self):
        product_ids = self.env['product.product']._name_search(
            '750000000012', operator='=', limit=100
        )
        self.assertEqual(
            set(product_ids),
            set((self.parent | self.open_box | self.refurbished).ids),
        )

    def test_child_requires_line_parent(self):
        with self.assertRaises(ValidationError):
            self.env['product.product'].create({
                'name': 'Activado sin padre',
                'systore_product_condition': 'activated',
            })

        with self.assertRaises(ValidationError):
            self.env['product.product'].create({
                'name': 'Activado con padre incorrecto',
                'systore_product_condition': 'activated',
                'systore_parent_product_id': self.open_box.id,
            })

    def test_receipt_accepts_parent_code_without_duplicating_it(self):
        line = self.env['stock.receipt.upc.wizard.line'].new({
            'product_id': self.open_box.id,
            'upc_ean': self.parent.barcode,
        })

        self.assertTrue(line._validate_and_register_barcode())
        self.assertFalse(self.env['product.barcode.multi'].search_count([
            ('name', '=', self.parent.barcode),
            ('product_id', '=', self.open_box.id),
        ]))

    def test_picking_accepts_family_additional_code_for_expected_child(self):
        wizard = self.env['stock.picking.upc.wizard'].create({})
        line = self.env['stock.picking.upc.wizard.line'].create({
            'wizard_id': wizard.id,
            'product_id': self.refurbished.id,
            'upc_ean': '750000000012',
        })

        self.assertTrue(line._validate_scanned_barcode())
