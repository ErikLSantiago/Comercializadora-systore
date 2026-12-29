from odoo.addons.marketplace_fees.hooks import prepare_estimate_columns


def migrate(cr, version):
    prepare_estimate_columns(cr)
    # Los productos de servicio eran obligatorios en la versión anterior.
    for column in ("commission_product_id", "shipping_product_id"):
        cr.execute("""
            SELECT 1 FROM information_schema.columns
            WHERE table_schema = current_schema()
              AND table_name = 'product_marketplace_fee_config' AND column_name = %s
        """, (column,))
        if cr.fetchone():
            cr.execute(f"ALTER TABLE product_marketplace_fee_config ALTER COLUMN {column} DROP NOT NULL")
