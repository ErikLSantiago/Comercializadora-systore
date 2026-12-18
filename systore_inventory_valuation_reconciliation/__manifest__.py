{
    "name": "Conciliación de inventario por lote",
    "version": "18.0.1.0.0",
    "category": "Inventory/Reporting",
    "summary": "Inventario inicial, entradas, salidas y cierre costeados por PO + SKU",
    "author": "Systore",
    "license": "LGPL-3",
    "depends": [
        "stock",
        "purchase_stock",
        "web",
        "systore_purchase_supply_dashboard",
        "systore_sales_cost_analytics",
    ],
    "data": [
        "security/security.xml",
        "security/ir.model.access.csv",
        "views/valuation_line_views.xml",
        "views/dashboard_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "systore_inventory_valuation_reconciliation/static/src/js/dashboard.js",
            "systore_inventory_valuation_reconciliation/static/src/xml/dashboard.xml",
            "systore_inventory_valuation_reconciliation/static/src/scss/dashboard.scss",
        ],
    },
    "application": True,
    "installable": True,
}
