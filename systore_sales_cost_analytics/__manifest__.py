# -*- coding: utf-8 -*-
{
    'name': 'Analítica de ventas',
    'version': '18.0.1.5.10',
    'category': 'Sales/Reporting',
    'summary': 'Analítica consolidada de ventas, devoluciones, costos, margen y trazabilidad por lote.',
    'author': 'Systore',
    'license': 'LGPL-3',
    'depends': ['web', 'account', 'sale_stock', 'purchase_stock', 'collection_control',
                'systore_po_lot_cost_report'],
    'data': [
        'security/security.xml',
        'data/sales_channel_data.xml',
        'security/ir.model.access.csv',
        'views/account_account_views.xml',
        'wizard/rebuild_wizard_views.xml',
        'wizard/cost_import_wizard_views.xml',
        'views/sales_cost_analytics_views.xml',
        'views/dashboard_views.xml',
        'views/configuration_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'systore_sales_cost_analytics/static/src/js/dashboard.js',
            'systore_sales_cost_analytics/static/src/xml/dashboard.xml',
            'systore_sales_cost_analytics/static/src/css/dashboard.css',
        ],
    },
    'images': ['static/description/icon.png'],
    'post_init_hook': 'post_init_hook',
    'application': True,
    'installable': True,
}
