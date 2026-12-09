from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.osv import expression


PRODUCT_CONDITION_SELECTION = [
    ('line', 'Línea (Nuevo)'),
    ('refurbished', 'Reacondicionado'),
    ('open_box', 'Abierto (Open Box)'),
    ('activated', 'Activado'),
]


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    systore_product_condition = fields.Selection(
        selection=PRODUCT_CONDITION_SELECTION,
        string='Tipo de producto',
        required=True,
        default='line',
        help='Clasificación comercial usada para validar UPC/EAN compartidos.',
    )
    systore_parent_product_id = fields.Many2one(
        'product.product',
        string='Producto padre (Línea/Nuevo)',
        ondelete='restrict',
        help=(
            'Producto Línea/Nuevo que agrupa los UPC/EAN principales y adicionales '
            'aceptados por toda la familia. El inventario y la trazabilidad permanecen '
            'en el producto esperado.'
        ),
    )
    systore_family_barcode_search = fields.Char(
        string='Buscar UPC de familia',
        compute='_compute_systore_family_barcode_search',
        search='_search_systore_family_barcode',
    )

    def _compute_systore_family_barcode_search(self):
        for template in self:
            template.systore_family_barcode_search = False

    @api.model
    def _search_systore_family_barcode(self, operator, value):
        product_ids = self.env['product.product']._systore_family_product_ids_from_barcode(
            operator, value
        )
        return [('product_variant_ids', 'in', product_ids)]

    @api.onchange('systore_product_condition')
    def _onchange_systore_product_condition(self):
        for template in self:
            if template.systore_product_condition == 'line':
                template.systore_parent_product_id = False

    @api.constrains('systore_product_condition', 'systore_parent_product_id')
    def _check_systore_product_family(self):
        for template in self:
            condition = template.systore_product_condition
            parent = template.systore_parent_product_id
            children = self.search([
                ('id', '!=', template.id),
                ('systore_parent_product_id', 'in', template.product_variant_ids.ids),
            ], limit=1)

            if condition == 'line':
                if parent:
                    raise ValidationError(_(
                        'Un producto Línea/Nuevo no puede tener un producto padre.'
                    ))
                continue

            if children:
                raise ValidationError(_(
                    'El producto %s no puede dejar de ser Línea/Nuevo porque es padre '
                    'de otros productos.'
                ) % template.display_name)

            if not parent:
                raise ValidationError(_(
                    'Debe asignar un producto padre Línea/Nuevo para los productos '
                    'Reacondicionados, Abiertos o Activados.'
                ))
            if parent.product_tmpl_id == template:
                raise ValidationError(_('Un producto no puede ser su propio producto padre.'))
            if parent.systore_product_condition != 'line':
                raise ValidationError(_(
                    'El producto padre %s debe ser de tipo Línea/Nuevo.'
                ) % parent.display_name)


class ProductProduct(models.Model):
    _inherit = 'product.product'

    systore_variant_family_barcode_search = fields.Char(
        string='Buscar UPC de familia',
        compute='_compute_systore_variant_family_barcode_search',
        search='_search_systore_variant_family_barcode',
    )

    def _compute_systore_variant_family_barcode_search(self):
        for product in self:
            product.systore_variant_family_barcode_search = False

    def _systore_upc_family_products(self):
        """Return every product related through the same Línea/New root."""
        family_products = self.env['product.product']
        roots = self.env['product.product']
        for product in self:
            root = (
                product.systore_parent_product_id
                if product.systore_product_condition != 'line'
                and product.systore_parent_product_id
                else product
            )
            roots |= root

        if roots:
            family_products |= roots
            family_products |= self.search([
                ('systore_parent_product_id', 'in', roots.ids),
            ])
        return family_products

    def _systore_upc_candidate_products(self):
        """Products whose primary or additional codes are valid for this product."""
        self.ensure_one()
        return self._systore_upc_family_products()

    def _systore_matches_upc(self, barcode):
        """Accept primary and additional codes from every product in the family."""
        self.ensure_one()
        barcode = (barcode or '').strip()
        if not barcode:
            return False

        candidates = self._systore_upc_candidate_products().sudo()
        if any(product.barcode == barcode for product in candidates):
            return True

        return bool(self.env['product.barcode.multi'].sudo().search_count([
            ('name', '=', barcode),
            ('product_id', 'in', candidates.ids),
        ]))

    @api.model
    def _systore_family_product_ids_from_barcode(self, operator, value):
        supported_operators = {'=', '=like', '=ilike', 'like', 'ilike'}
        if not value or operator not in supported_operators:
            return []

        matched_products = self.sudo().search([
            '|',
            ('barcode', operator, value),
            ('barcode_ids.name', operator, value),
        ])
        return matched_products._systore_upc_family_products().ids

    @api.model
    def _search_systore_variant_family_barcode(self, operator, value):
        return [
            ('id', 'in', self._systore_family_product_ids_from_barcode(operator, value)),
        ]

    @api.model
    def _name_search(self, name, args=None, operator='ilike', limit=100, order=None):
        args = args or []
        domain = []
        if name:
            domain = [
                '|', '|', '|', '|',
                ('name', operator, name),
                ('default_code', operator, name),
                ('barcode', operator, name),
                ('barcode_ids', operator, name),
                ('systore_variant_family_barcode_search', operator, name),
            ]
        return self._search(
            expression.AND([domain, args]),
            limit=limit,
            order=order,
        )
