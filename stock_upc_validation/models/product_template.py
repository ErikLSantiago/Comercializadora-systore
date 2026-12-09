from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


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
            'Producto Línea/Nuevo cuyo UPC/EAN también puede escanearse para este '
            'producto. El inventario y la trazabilidad permanecen en el producto hijo.'
        ),
    )
    systore_family_upc = fields.Char(
        string='UPC familiar',
        compute='_compute_systore_family_upc',
        help='UPC principal aceptado desde el producto padre Línea/Nuevo.',
    )

    @api.depends(
        'barcode',
        'systore_product_condition',
        'systore_parent_product_id',
        'systore_parent_product_id.barcode',
    )
    def _compute_systore_family_upc(self):
        for template in self:
            if template.systore_product_condition == 'line':
                template.systore_family_upc = template.barcode or False
            else:
                template.systore_family_upc = template.systore_parent_product_id.barcode or False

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

    def _systore_upc_candidate_products(self):
        """Products whose codes are valid for the expected stock product."""
        self.ensure_one()
        candidates = self
        if self.systore_product_condition != 'line' and self.systore_parent_product_id:
            candidates |= self.systore_parent_product_id
        return candidates

    def _systore_matches_upc(self, barcode):
        """Accept this product's codes and, for children, its exact parent's codes."""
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
