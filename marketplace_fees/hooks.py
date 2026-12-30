def prepare_estimate_columns(cr):
    # No aplicar las tarifas actuales a las ventas anteriores a esta versión.
    cr.execute("""
        ALTER TABLE sale_order_line
            ADD COLUMN IF NOT EXISTS marketplace_category_name varchar,
            ADD COLUMN IF NOT EXISTS marketplace_retention_percent double precision,
            ADD COLUMN IF NOT EXISTS marketplace_retention numeric,
            ADD COLUMN IF NOT EXISTS marketplace_rate_status varchar,
            ADD COLUMN IF NOT EXISTS marketplace_percent double precision,
            ADD COLUMN IF NOT EXISTS marketplace_shipping_unit double precision,
            ADD COLUMN IF NOT EXISTS marketplace_commission numeric,
            ADD COLUMN IF NOT EXISTS marketplace_shipping numeric
    """)
    cr.execute("""
        ALTER TABLE sale_order
            ADD COLUMN IF NOT EXISTS marketplace_retention_total numeric,
            ADD COLUMN IF NOT EXISTS marketplace_commission_total numeric,
            ADD COLUMN IF NOT EXISTS marketplace_shipping_total numeric,
            ADD COLUMN IF NOT EXISTS marketplace_has_rates boolean,
            ADD COLUMN IF NOT EXISTS marketplace_missing_count integer
    """)


def pre_init_hook(env):
    prepare_estimate_columns(env.cr)
