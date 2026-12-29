# -*- coding: utf-8 -*-
{
    "name": "Marketplace Fees",
    "summary": "Categorías de marketplace, comisiones, retenciones y envíos estimados",
    "description": "Muestra estimaciones en los pedidos de venta sin crear cargos ni modificar las facturas.",
    "version": "18.0.2.1.0",
    "author": "Systore + ChatGPT",
    "license": "OEEL-1",
    "website": "https://www.systore.com.mx",
    "category": "Ventas/Contabilidad",
    "depends": ["sale_management", "product", "odoo_connector_api_producteca"],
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