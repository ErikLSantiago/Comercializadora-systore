# -*- coding: utf-8 -*-
{
    "name": "Marketplace Fees",
    "summary": "Precios sugeridos por costo de lote, ganancia y tarifas de marketplace",
    "description": "Muestra estimaciones en los pedidos de venta sin crear cargos ni modificar las facturas.",
    "version": "18.0.2.2.1",
    "author": "Systore + ChatGPT",
    "license": "OEEL-1",
    "website": "https://www.systore.com.mx",
    "category": "Ventas/Contabilidad",
    "depends": ["sale_management", "product", "odoo_connector_api_producteca", "systore_po_lot_cost_report"],
    "data": [
        "security/ir.model.access.csv",
        "views/fee_config_views.xml",
        "views/product_views.xml",
        "views/sale_views.xml"
    ],
    "pre_init_hook": "pre_init_hook",
    "installable": True,
    "application": False
}