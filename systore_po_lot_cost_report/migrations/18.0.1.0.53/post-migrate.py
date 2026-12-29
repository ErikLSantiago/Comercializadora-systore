import logging

from odoo import SUPERUSER_ID, api
from odoo.exceptions import ValidationError


_logger = logging.getLogger(__name__)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, dict(active_test=False, systore_migrating_box=True))
    templates = env['product.template']
    products = env['product.product']
    legacy = templates.search([
        ('systore_is_open_box', '=', True),
        ('systore_product_condition', '=', 'line'),
        ('systore_parent_product_id', '=', False),
    ])
    for child in legacy:
        sku = (child.systore_open_box_origin_sku or '').strip()
        parents = products.search([
            ('default_code', '=', sku),
            ('product_tmpl_id', '!=', child.id),
            ('product_tmpl_id.systore_product_condition', '=', 'line'),
            ('product_tmpl_id.systore_is_open_box', '=', False),
            ('company_id', 'in', [False, child.company_id.id]),
        ], limit=2) if sku else products
        if len(parents) == 1:
            try:
                with cr.savepoint():
                    child.write({
                        'systore_product_condition': 'open_box',
                        'systore_parent_product_id': parents.id,
                    })
                continue
            except ValidationError:
                _logger.warning("Familia UPC incompatible en plantilla %s", child.id)
        child.write({'systore_pending_box_parent': True})
        _logger.warning("Revisar padre Open Box en plantilla %s", child.id)
