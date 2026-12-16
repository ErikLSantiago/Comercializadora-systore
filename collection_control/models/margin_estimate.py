from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

from .ledger import marketplace_margin_estimate


class MarketplaceMarginCategory(models.Model):
    _name = 'mkp.margin.category'
    _description = 'Categoría de comisión por marketplace'
    _order = 'channel_binding_id, name'

    name = fields.Char('Categoría del marketplace', required=True, index=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company, index=True)
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id', readonly=True)
    channel_binding_id = fields.Many2one(
        'producteca.channel.binding', string='Canal de Producteca', required=True,
        index=True, ondelete='restrict',
    )
    commission_percent = fields.Float('Comisión fija (%)', default=0)
    shipping_amount = fields.Monetary('Envío estimado', currency_field='currency_id', default=0)
    tax_percent = fields.Float('Impuestos / retenciones (%)', default=0)
    other_commission_percent = fields.Float('Otras comisiones (%)', default=0)
    target_margin_percent = fields.Float('Margen meta (%)', default=6)

    _sql_constraints = [(
        'mkp_margin_category_unique',
        'unique(company_id, channel_binding_id, name)',
        'La categoría ya existe para este canal y compañía.',
    )]

    @api.constrains('commission_percent', 'shipping_amount', 'tax_percent',
                    'other_commission_percent', 'target_margin_percent')
    def _check_nonnegative_values(self):
        for record in self:
            if any(value < 0 for value in (
                    record.commission_percent, record.shipping_amount,
                    record.tax_percent, record.other_commission_percent,
                    record.target_margin_percent)):
                raise ValidationError(_(
                    'Las comisiones, impuestos, envío y margen meta no pueden ser negativos.'
                ))


class MarketplaceMarginEstimate(models.Model):
    _name = 'mkp.margin.estimate'
    _description = 'Calculadora de margen de marketplace'
    _order = 'write_date desc, id desc'
    _rec_name = 'product_id'

    active = fields.Boolean(default=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company, index=True)
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id', readonly=True)
    sale_line_id = fields.Many2one(
        'sale.order.line', string='Venta importada', index=True, ondelete='set null',
        help='Opcional. Precarga producto, cantidad, precio vendido y canal de una venta importada desde Producteca.',
    )
    sale_order_id = fields.Many2one(
        'sale.order', string='Orden de venta', related='sale_line_id.order_id',
        store=True, readonly=True, index=True,
    )
    product_id = fields.Many2one('product.product', string='Producto', required=True, index=True, ondelete='restrict')
    channel_binding_id = fields.Many2one(
        'producteca.channel.binding', string='Canal de Producteca', required=True,
        index=True, ondelete='restrict',
    )
    category_id = fields.Many2one(
        'mkp.margin.category', string='Categoría del marketplace', required=True,
        index=True, ondelete='restrict',
    )
    quantity = fields.Float('Cantidad', required=True, default=1)
    sale_unit_price = fields.Monetary(
        'Precio de venta unitario', currency_field='currency_id', required=True,
        help='Se captura manualmente; al elegir una venta importada se usa el precio después del descuento.',
    )
    unit_cost = fields.Monetary(
        'Costo unitario', currency_field='currency_id', required=True,
        help='Se sugiere el costo actual del producto y puede ajustarse para simular.',
    )
    commission_percent = fields.Float('Comisión fija (%)', default=0)
    shipping_amount = fields.Monetary(
        'Envío estimado', currency_field='currency_id', default=0,
        help='Importe total estimado del envío para la operación.',
    )
    tax_percent = fields.Float('Impuestos / retenciones (%)', default=0)
    other_commission_percent = fields.Float('Otras comisiones (%)', default=0)
    target_margin_percent = fields.Float('Margen meta (%)', default=6)

    gross_amount = fields.Monetary('Venta estimada', currency_field='currency_id', compute='_compute_margin', store=True)
    cost_amount = fields.Monetary('Costo total', currency_field='currency_id', compute='_compute_margin', store=True)
    commission_amount = fields.Monetary('Comisión estimada', currency_field='currency_id', compute='_compute_margin', store=True)
    tax_amount = fields.Monetary('Impuestos estimados', currency_field='currency_id', compute='_compute_margin', store=True)
    other_commission_amount = fields.Monetary('Otras comisiones estimadas', currency_field='currency_id', compute='_compute_margin', store=True)
    total_expense_amount = fields.Monetary('Costo y gastos totales', currency_field='currency_id', compute='_compute_margin', store=True)
    estimated_profit = fields.Monetary('Utilidad estimada', currency_field='currency_id', compute='_compute_margin', store=True)
    estimated_margin_percent = fields.Float('Margen estimado (%)', compute='_compute_margin', store=True)
    margin_status = fields.Selection([
        ('green', 'Buen margen'),
        ('yellow', 'Debajo de la meta'),
        ('red', 'Sin margen / pérdida'),
    ], string='Semáforo', compute='_compute_margin', store=True, index=True)

    @api.depends('quantity', 'sale_unit_price', 'unit_cost', 'commission_percent',
                 'shipping_amount', 'tax_percent', 'other_commission_percent',
                 'target_margin_percent')
    def _compute_margin(self):
        for record in self:
            result = marketplace_margin_estimate(
                quantity=record.quantity,
                sale_unit_price=record.sale_unit_price,
                unit_cost=record.unit_cost,
                commission_percent=record.commission_percent,
                shipping_amount=record.shipping_amount,
                tax_percent=record.tax_percent,
                other_commission_percent=record.other_commission_percent,
                target_margin_percent=record.target_margin_percent,
            )
            for field_name, value in result.items():
                record[field_name] = value if field_name == 'margin_status' else float(value)

    @api.onchange('product_id')
    def _onchange_product_id(self):
        if self.product_id and not self.sale_line_id:
            self.unit_cost = self.product_id.with_company(self.company_id).standard_price

    @api.onchange('sale_line_id')
    def _onchange_sale_line_id(self):
        if self.sale_line_id:
            line = self.sale_line_id
            company = line.company_id
            price = line.price_unit * (1 - (line.discount or 0) / 100)
            conversion_date = fields.Date.to_date(line.order_id.date_order) or fields.Date.context_today(self)
            self.company_id = company
            self.product_id = line.product_id
            self.quantity = abs(line.product_uom_qty or 1)
            self.sale_unit_price = line.currency_id._convert(
                price, company.currency_id, company, conversion_date,
            )
            self.unit_cost = line.product_id.with_company(company).standard_price
            self.channel_binding_id = line.order_id.producteca_channel_binding

    @api.onchange('channel_binding_id')
    def _onchange_channel_binding_id(self):
        if self.category_id.channel_binding_id != self.channel_binding_id:
            self.category_id = False

    @api.onchange('category_id')
    def _onchange_category_id(self):
        category = self.category_id
        if category:
            self.channel_binding_id = category.channel_binding_id
            self.commission_percent = category.commission_percent
            self.shipping_amount = category.shipping_amount
            self.tax_percent = category.tax_percent
            self.other_commission_percent = category.other_commission_percent
            self.target_margin_percent = category.target_margin_percent

    @api.constrains('quantity', 'sale_unit_price', 'unit_cost', 'commission_percent',
                    'shipping_amount', 'tax_percent', 'other_commission_percent',
                    'target_margin_percent', 'category_id', 'channel_binding_id')
    def _check_estimate_values(self):
        for record in self:
            if record.quantity <= 0:
                raise ValidationError(_('La cantidad debe ser mayor a cero.'))
            if record.category_id.channel_binding_id != record.channel_binding_id:
                raise ValidationError(_('La categoría debe pertenecer al canal de Producteca seleccionado.'))
            if record.category_id.company_id != record.company_id:
                raise ValidationError(_('La categoría debe pertenecer a la compañía de la estimación.'))
            if any(value < 0 for value in (
                    record.sale_unit_price, record.unit_cost,
                    record.commission_percent, record.shipping_amount,
                    record.tax_percent, record.other_commission_percent,
                    record.target_margin_percent)):
                raise ValidationError(_(
                    'El precio, costo, comisiones, impuestos, envío y margen meta no pueden ser negativos.'
                ))
