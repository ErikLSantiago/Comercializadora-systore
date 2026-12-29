from odoo.addons.marketplace_fees.hooks import prepare_estimate_columns


def migrate(cr, version):
    prepare_estimate_columns(cr)
