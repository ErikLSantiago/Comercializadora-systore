from odoo import fields, models


MOVEMENT_SELECTION = [
    ("opening", "Inventario inicial"),
    ("vendor_entry", "Entrada de proveedor"),
    ("customer_exit", "Salida a cliente"),
    ("customer_return", "Reingreso de cliente"),
    ("vendor_return", "Devolución a proveedor"),
    ("transfer_in", "Traspaso de entrada"),
    ("transfer_out", "Traspaso de salida"),
    ("other_entry", "Otra entrada"),
    ("other_exit", "Otra salida"),
    ("internal_transfer", "Traspaso interno"),
    ("closing", "Inventario final"),
]


class SystoreInventoryValuationLine(models.TransientModel):
    _name = "systore.inventory.valuation.line"
    _description = "Detalle temporal de conciliación de inventario"
    _order = "movement_date desc, id desc"
    _transient_max_hours = 4

    company_id = fields.Many2one("res.company", required=True, index=True, readonly=True)
    currency_id = fields.Many2one(
        "res.currency", related="company_id.currency_id", readonly=True
    )
    movement_type = fields.Selection(
        MOVEMENT_SELECTION, string="Tipo", required=True, index=True, readonly=True
    )
    movement_date = fields.Datetime(string="Fecha", index=True, readonly=True)
    warehouse_id = fields.Many2one(
        "stock.warehouse", string="Almacén", index=True, readonly=True
    )
    source_warehouse_id = fields.Many2one(
        "stock.warehouse", string="Almacén origen", readonly=True
    )
    destination_warehouse_id = fields.Many2one(
        "stock.warehouse", string="Almacén destino", readonly=True
    )
    location_id = fields.Many2one("stock.location", string="Desde", readonly=True)
    location_dest_id = fields.Many2one("stock.location", string="Hacia", readonly=True)
    product_id = fields.Many2one(
        "product.product", string="Producto", required=True, index=True, readonly=True
    )
    sku = fields.Char(string="SKU", index=True, readonly=True)
    lot_id = fields.Many2one("stock.lot", string="Lote / PO", index=True, readonly=True)
    code = fields.Char(string="Code PO + SKU", index=True, readonly=True)
    quantity = fields.Float(string="Cantidad", digits="Product Unit of Measure", readonly=True)
    unit_cost = fields.Monetary(
        string="Costo unitario", currency_field="currency_id", readonly=True
    )
    total_value = fields.Monetary(
        string="Valor", currency_field="currency_id", readonly=True
    )
    billing_state = fields.Selection([
        ("invoiced", "Facturada"),
        ("partial", "Parcialmente facturada"),
        ("unbilled", "Sin factura"),
        ("not_applicable", "No aplica"),
    ], string="Facturación", index=True, readonly=True)
    invoiced_quantity = fields.Float(
        string="Cantidad facturada", digits="Product Unit of Measure", readonly=True
    )
    unbilled_quantity = fields.Float(
        string="Cantidad sin factura", digits="Product Unit of Measure", readonly=True
    )
    invoiced_cost = fields.Monetary(
        string="Costo facturado", currency_field="currency_id", readonly=True
    )
    unbilled_cost = fields.Monetary(
        string="Costo sin factura", currency_field="currency_id", readonly=True
    )
    sale_order_id = fields.Many2one("sale.order", string="Venta", readonly=True)
    invoice_id = fields.Many2one("account.move", string="Factura", readonly=True)
    recognition_state = fields.Selection([
        ("ok", "Reconocido"),
        ("no_lot", "Sin lote"),
        ("no_purchase", "Sin PO"),
        ("no_product", "SKU no está en la PO"),
        ("no_cost", "Sin costo"),
    ], string="Reconocimiento", index=True, readonly=True)
    note = fields.Char(string="Observación", readonly=True)
    purchase_order_id = fields.Many2one("purchase.order", string="PO", readonly=True)
    purchase_line_id = fields.Many2one(
        "purchase.order.line", string="Línea PO", readonly=True
    )
    vendor_id = fields.Many2one("res.partner", string="Proveedor", readonly=True)
    stock_move_line_id = fields.Many2one(
        "stock.move.line", string="Movimiento", readonly=True
    )
    picking_id = fields.Many2one("stock.picking", string="Transferencia", readonly=True)
