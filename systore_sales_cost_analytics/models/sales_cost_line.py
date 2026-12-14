# -*- coding: utf-8 -*-
import re
import unicodedata
from collections import defaultdict
from datetime import datetime, time, timedelta

from odoo import api, fields, models, _
from odoo.exceptions import UserError
from odoo.osv import expression
from odoo.tools.safe_eval import safe_eval


class SystoreSalesCostLine(models.Model):
    _name = 'systore.sales.cost.line'
    _description = 'Analítica consolidada de venta, factura, lote y costo'
    _order = 'invoice_date desc, invoice_id desc, product_id, lot_name'
    _rec_name = 'display_name'

    company_id = fields.Many2one('res.company', required=True, index=True, readonly=True)
    company_currency_id = fields.Many2one('res.currency', related='company_id.currency_id', readonly=True)

    invoice_date = fields.Date(string='Fecha factura', index=True, readonly=True)
    invoice_id = fields.Many2one('account.move', string='Factura', index=True, readonly=True, ondelete='cascade')
    invoice_line_id = fields.Many2one('account.move.line', string='Línea factura', index=True, readonly=True, ondelete='cascade')
    move_name = fields.Char(string='Número factura', index=True, readonly=True)
    invoice_origin = fields.Char(string='Orden de venta factura (Origen)', index=True, readonly=True)
    sale_origin = fields.Char(string='Origen movimiento', index=True, readonly=True)
    order_base = fields.Char(string='Orden base', index=True, readonly=True)
    ref = fields.Char(string='Referencia', readonly=True)

    account_id = fields.Many2one('account.account', string='Cuenta contable', index=True, readonly=True)
    is_transit_return = fields.Boolean(string='Devolución en tránsito', compute='_compute_is_transit_return', store=True)

    partner_id = fields.Many2one('res.partner', string='Cliente de factura', index=True, readonly=True)
    customer_contact_id = fields.Many2one('res.partner', string='Contacto del cliente', index=True, readonly=True)
    product_id = fields.Many2one('product.product', string='Producto', index=True, readonly=True)
    sku = fields.Char(string='SKU', index=True, readonly=True)
    product_name = fields.Char(string='Nombre del producto (Producto/Nombre)', readonly=True)
    product_category_id = fields.Many2one('product.category', string='Categoría de producto', related='product_id.categ_id', store=True, index=True, readonly=True)
    product_condition = fields.Selection([('line', 'De línea'), ('open_box', 'Open Box')], string='Tipo de producto', compute='_compute_product_condition', store=True, index=True, readonly=True)

    invoice_quantity = fields.Float(string='Cantidad facturada', readonly=True)
    matched_quantity = fields.Float(string='Piezas facturadas', readonly=True)
    invoice_credit = fields.Monetary(string='Crédito', currency_field='company_currency_id', readonly=True)
    invoice_debit = fields.Monetary(string='Débito', currency_field='company_currency_id', readonly=True)
    accounting_amount = fields.Monetary(string='Venta contable', currency_field='company_currency_id', readonly=True,
        help='Crédito menos débito de la línea contable.')
    allocated_sale_amount = fields.Monetary(string='Venta asignada', currency_field='company_currency_id', readonly=True,
        help='Venta contable distribuida proporcionalmente entre los lotes conciliados.')

    sale_order_id = fields.Many2one('sale.order', string='Pedido de venta', index=True, readonly=True)
    sale_order_creation_date = fields.Datetime(
        string='Fecha de creación del pedido', related='sale_order_id.create_date',
        store=True, index=True, readonly=True,
    )
    salesperson_id = fields.Many2one('res.users', string='Vendedor', index=True, readonly=True)
    analytic_role = fields.Selection([('sale', 'Venta bruta'), ('transit_return', 'Devolución en tránsito')], string='Rol analítico', default='sale', index=True, readonly=True)
    sales_channel_id = fields.Many2one('systore.sales.channel', string='Canal de venta', compute='_compute_sales_channel', store=True, index=True, readonly=True)
    sales_channel = fields.Char(string='Canal de venta (texto)', compute='_compute_sales_channel', store=True, index=True, readonly=True)
    transit_account_id = fields.Many2one('account.account', string='Cuenta Tránsito contraparte', compute='_compute_sale_state', store=True, readonly=True, index=True)
    marketplace_order_number = fields.Char(string='Número de orden mkp', index=True, readonly=True)
    sale_state = fields.Selection([
        ('sale', 'Venta'),
        ('return', 'Devolución'),
    ], string='Estado de venta', compute='_compute_sale_state', store=True, index=True, readonly=True)
    sale_order_line_id = fields.Many2one('sale.order.line', string='Línea de venta', index=True, readonly=True)
    stock_move_line_id = fields.Many2one('stock.move.line', string='Movimiento de stock', index=True, readonly=True)
    picking_id = fields.Many2one('stock.picking', string='Transferencia', index=True, readonly=True)
    movement_date = fields.Datetime(string='Fecha movimiento', index=True, readonly=True)
    location_id = fields.Many2one('stock.location', string='Desde', readonly=True)
    location_dest_id = fields.Many2one('stock.location', string='A', readonly=True)
    physical_move_type = fields.Selection([
        ('sale', 'Salida a cliente'),
        ('return', 'Retorno desde cliente'),
        ('other', 'Otro'),
        ('none', 'Sin movimiento'),
    ], string='Movimiento físico', index=True, readonly=True)

    lot_id = fields.Many2one('stock.lot', string='Lote', index=True, readonly=True)
    lot_name = fields.Char(string='Lote / referencia OC', index=True, readonly=True)
    invoice_match_code = fields.Char(string='Code Orden', index=True, readonly=True,
        help='Orden base + SKU. Llave de auditoría/fallback para factura contra movimiento.')
    cost_match_code = fields.Char(string='Code Cost', index=True, readonly=True,
        help='Lote + SKU. Llave de auditoría/fallback para movimiento contra compra.')

    purchase_order_id = fields.Many2one('purchase.order', string='Orden de compra', index=True, readonly=True)
    purchase_order_line_id = fields.Many2one('purchase.order.line', string='Línea OC', index=True, readonly=True)
    vendor_id = fields.Many2one('res.partner', string='Proveedor', index=True, readonly=True)
    purchase_date = fields.Datetime(string='Fecha OC', index=True, readonly=True)
    purchase_currency_id = fields.Many2one('res.currency', string='Moneda OC', readonly=True)
    purchase_unit_cost = fields.Monetary(string='Costo unitario OC', currency_field='purchase_currency_id', readonly=True)
    unit_cost_company = fields.Monetary(string='Costo unitario', currency_field='company_currency_id', readonly=False,
        help='Costo automático de OC. Si no existe línea de compra, un Administrador de Analítica puede capturarlo manualmente; el valor se conserva por Producto + Lote.')
    cost_source = fields.Selection([('purchase', 'Orden de compra'), ('manual', 'Manual'), ('none', 'Sin costo')],
        string='Origen del costo', default='none', index=True, readonly=True)
    manual_cost_id = fields.Many2one('systore.manual.cost', string='Costo manual aplicado', readonly=True, ondelete='set null')
    allocated_cost = fields.Monetary(string='Costo asignado', currency_field='company_currency_id', readonly=True,
        help='Campo técnico conservado por compatibilidad. Equivale al costo total de la cantidad conciliada.')
    total_cost = fields.Monetary(string='Costo total', currency_field='company_currency_id', compute='_compute_profit', store=True)
    unit_sale_price = fields.Monetary(string='Precio de venta unitario', currency_field='company_currency_id', compute='_compute_profit', store=True)
    gross_profit = fields.Monetary(string='Utilidad', currency_field='company_currency_id', compute='_compute_profit', store=True,
        help='Utilidad unitaria: Precio de venta unitario menos Costo unitario.')
    total_profit = fields.Monetary(string='Utilidad total', currency_field='company_currency_id', compute='_compute_profit', store=True)
    gross_margin = fields.Float(string='Margen %', compute='_compute_profit', store=True, group_operator='avg')

    commission_amount = fields.Monetary(string='Comisiones', currency_field='company_currency_id', readonly=True)
    other_commission_amount = fields.Monetary(string='Otras comisiones', currency_field='company_currency_id', readonly=True)
    killer_commission_amount = fields.Monetary(string='Comisión killer', currency_field='company_currency_id', readonly=True)
    coupon_commission_amount = fields.Monetary(string='Comisión cupón', currency_field='company_currency_id', readonly=True)
    coupon_amount = fields.Monetary(string='Cupón', currency_field='company_currency_id', readonly=True)
    killer_amount = fields.Monetary(string='Killer', currency_field='company_currency_id', readonly=True)
    collection_tax_amount = fields.Monetary(string='Impuestos / retenciones de cobranza', currency_field='company_currency_id', readonly=True)
    collection_shipping_amount = fields.Monetary(string='Envío de cobranza', currency_field='company_currency_id', readonly=True)
    wholesale_expense_amount = fields.Monetary(string='Gasto general de Mayoreo', currency_field='company_currency_id', readonly=True)
    commission_total = fields.Monetary(string='Comisión total', currency_field='company_currency_id', compute='_compute_commercial', store=True)
    commission_unit = fields.Monetary(string='Comisión unitaria', currency_field='company_currency_id', compute='_compute_commercial', store=True)
    collection_expense = fields.Monetary(string='Gasto de cobranza', currency_field='company_currency_id', compute='_compute_commercial', store=True)
    commercial_unit_cost = fields.Monetary(string='Costo unitario comercial', currency_field='company_currency_id', compute='_compute_commercial', store=True)
    commercial_cost = fields.Monetary(string='Costo comercial total', currency_field='company_currency_id', compute='_compute_commercial', store=True)
    commercial_profit = fields.Monetary(string='Utilidad comercial', currency_field='company_currency_id', compute='_compute_commercial', store=True)
    commercial_margin = fields.Float(string='Margen comercial', compute='_compute_commercial', store=True)
    commission_status = fields.Selection([
        ('linked', 'Revisión activa de cobranza'),
        ('legacy', 'Expediente histórico de cobranza'),
        ('wholesale', 'Gasto general de Mayoreo'),
        ('missing', 'Sin cobranza vinculada'),
        ('return', 'No aplica a devolución'),
        ('pending', 'Pendiente de actualizar'),
    ], default='pending', string='Origen de cobranza', readonly=True)

    @api.depends(
        'commission_amount', 'other_commission_amount', 'killer_commission_amount',
        'coupon_commission_amount', 'collection_tax_amount', 'collection_shipping_amount',
        'wholesale_expense_amount', 'matched_quantity', 'invoice_quantity',
        'total_cost', 'allocated_sale_amount', 'analytic_role', 'unit_cost_company',
    )
    def _compute_commercial(self):
        for rec in self:
            fee = (
                rec.commission_amount + rec.other_commission_amount
                + rec.killer_commission_amount + rec.coupon_commission_amount
            )
            expense = fee + rec.collection_tax_amount + rec.collection_shipping_amount + rec.wholesale_expense_amount
            qty = abs(rec.matched_quantity or rec.invoice_quantity or 0)
            rec.commission_total = fee
            rec.commission_unit = fee / qty if qty else 0
            rec.collection_expense = expense
            rec.commercial_unit_cost = rec.unit_cost_company + (expense / qty if qty else 0)
            rec.commercial_cost = (-rec.total_cost if rec.analytic_role == 'transit_return' else rec.total_cost) + expense
            rec.commercial_profit = rec.allocated_sale_amount - rec.commercial_cost
            rec.commercial_margin = rec.commercial_profit / rec.allocated_sale_amount if rec.allocated_sale_amount else 0

    reconciliation_state = fields.Selection([
        ('ok', 'Cuadre correcto'),
        ('no_stock', 'Sin movimiento/lote'),
        ('no_purchase', 'Sin compra'),
        ('no_cost', 'Sin costo'),
        ('qty_diff', 'Diferencia de cantidad'),
    ], string='Estado de cuadre', index=True, readonly=True)
    note = fields.Char(string='Observación', readonly=True)

    display_name = fields.Char(compute='_compute_display_name')
    export_line_id = fields.Integer(string='ID línea', compute='_compute_export_line_id', readonly=True)

    _sql_constraints = [
        ('invoice_stock_unique', 'unique(invoice_line_id, stock_move_line_id, lot_id)',
         'La combinación de línea de factura y movimiento/lote ya existe.'),
    ]

    @api.depends()
    def _compute_export_line_id(self):
        """Expone el ID interno de la línea para exportación/importación masiva de costos."""
        for rec in self:
            rec.export_line_id = rec.id or 0

    @api.model
    def _systore_normalize_text(self, value):
        value = (value or '').strip().lower()
        return ''.join(
            char for char in unicodedata.normalize('NFD', value)
            if unicodedata.category(char) != 'Mn'
        )

    @api.model
    def _systore_transit_counterpart(self, move):
        """Devuelve la cuenta 106.xx de Tránsito presente como contrapartida del asiento.

        En la operación de Systore, una factura cuya póliza contiene una cuenta 106.xx
        llamada Tránsito se considera devolución, aunque la línea de ingreso continúe
        contabilizada en una cuenta 401.xx de ventas.
        """
        if not move:
            return self.env['account.account']
        for line in move.line_ids:
            account = line.account_id
            code = (account.code or '').strip() if account else ''
            name = self._systore_normalize_text(account.name if account else '')
            if code.startswith('106.') and 'transito' in name:
                return account
        return self.env['account.account']

    @api.model
    def _systore_sales_channel_from_account(self, account):
        """Canal comercial definido por la cuenta 401.xx de la línea facturada."""
        code = ((account.code or '') if account else '').strip()
        marketplace = {
            '401.01.01', '401.01.04', '401.01.04.01', '401.01.03', '401.01.05',
            '401.01.06', '401.01.07', '401.01.08', '401.01.14', '401.01.13',
            '401.01.21', '401.01.15', '401.01.20',
        }
        if code in marketplace:
            return 'Marketplace'
        if code in {'401.01.10', '402.01.10'}:
            return 'Mayoreo'
        if code in {'401.01.16', '401.01.12'}:
            return 'Empleado'
        return 'Sin clasificar'

    @api.depends('analytic_role')
    def _compute_is_transit_return(self):
        for rec in self:
            rec.is_transit_return = rec.analytic_role == 'transit_return'

    @api.depends('analytic_role', 'invoice_id.line_ids.account_id', 'invoice_id.line_ids.account_id.code', 'invoice_id.line_ids.account_id.name')
    def _compute_sale_state(self):
        for rec in self:
            transit_account = rec._systore_transit_counterpart(rec.invoice_id)
            rec.transit_account_id = transit_account
            rec.sale_state = 'return' if rec.analytic_role == 'transit_return' else 'sale'

    @api.depends('product_id')
    def _compute_product_condition(self):
        for rec in self:
            product = rec.product_id
            tmpl = product.product_tmpl_id if product else False
            is_open_box = False
            if product and 'systore_is_open_box' in product._fields:
                is_open_box = bool(product.systore_is_open_box)
            elif tmpl and 'systore_is_open_box' in tmpl._fields:
                is_open_box = bool(tmpl.systore_is_open_box)
            rec.product_condition = 'open_box' if is_open_box else 'line'

    @api.depends('account_id.code', 'account_id.systore_sales_channel_id')
    def _compute_sales_channel(self):
        Channel = self.env['systore.sales.channel']
        for rec in self:
            channel = rec.account_id.systore_sales_channel_id
            if not channel:
                legacy_name = rec._systore_sales_channel_from_account(rec.account_id)
                channel = Channel.search([('name', '=', legacy_name)], limit=1) if legacy_name and legacy_name != 'Sin clasificar' else Channel
            rec.sales_channel_id = channel
            rec.sales_channel = channel.name if channel else 'Sin clasificar'

    @api.depends('allocated_sale_amount', 'matched_quantity', 'unit_cost_company')
    def _compute_profit(self):
        for rec in self:
            qty = abs(rec.matched_quantity or 0.0)
            rec.unit_sale_price = (rec.allocated_sale_amount / qty) if qty else 0.0
            rec.total_cost = (rec.unit_cost_company or 0.0) * qty
            # Utilidad solicitada a nivel unitario: precio unitario de venta - costo unitario.
            rec.gross_profit = (rec.unit_sale_price or 0.0) - (rec.unit_cost_company or 0.0)
            rec.total_profit = (rec.allocated_sale_amount or 0.0) - (rec.total_cost or 0.0)
            # Margen unitario; el widget percentage espera una razón (0.25 = 25 %).
            rec.gross_margin = (rec.gross_profit / rec.unit_sale_price) if rec.unit_sale_price else 0.0

    @api.depends('move_name', 'sku', 'lot_name')
    def _compute_display_name(self):
        for rec in self:
            rec.display_name = ' / '.join(filter(None, [rec.move_name, rec.sku, rec.lot_name])) or _('Analítica')

    @api.model
    def _systore_order_base(self, origin):
        origin = (origin or '').strip()
        if not origin:
            return ''
        match = re.search(r'PR-\d{9}', origin, flags=re.IGNORECASE)
        if match:
            return match.group(0).upper()
        return origin[:12]

    @api.model
    def _systore_ml_qty(self, ml):
        if 'quantity_product_uom' in ml._fields:
            return ml.quantity_product_uom or 0.0
        qty = getattr(ml, 'quantity', 0.0) or 0.0
        if ml.product_uom_id and ml.product_id.uom_id and ml.product_uom_id != ml.product_id.uom_id:
            return ml.product_uom_id._compute_quantity(qty, ml.product_id.uom_id)
        return qty

    @api.model
    def _systore_physical_type(self, ml):
        if not ml:
            return 'none'
        src = ml.location_id.usage
        dst = ml.location_dest_id.usage
        if dst == 'customer' and src != 'customer':
            return 'sale'
        if src == 'customer' and dst != 'customer':
            return 'return'
        return 'other'

    @api.model
    def _systore_find_stock_lines(self, aml, order_base, physical_type='sale'):
        """Obtiene movimientos candidatos del pedido, sin asumir que toda la entrega pertenece a esta factura."""
        MoveLine = self.env['stock.move.line'].sudo()
        sale_lines = aml.sale_line_ids if 'sale_line_ids' in aml._fields else self.env['sale.order.line']
        result = self.env['stock.move.line']
        if sale_lines:
            moves = sale_lines.mapped('move_ids').filtered(lambda m: m.state == 'done' and m.product_id == aml.product_id)
            result = moves.mapped('move_line_ids').filtered(
                lambda ml: self._systore_physical_type(ml) == physical_type and self._systore_ml_qty(ml) > 0
            )
        if result:
            return result.sorted(lambda ml: (ml.date or fields.Datetime.now(), ml.id))

        if order_base:
            domain = [
                ('state', '=', 'done'),
                ('product_id', '=', aml.product_id.id),
                '|', ('picking_id.origin', 'ilike', order_base), ('move_id.origin', 'ilike', order_base),
            ]
            result = MoveLine.search(domain, order='date,id')
            result = result.filtered(lambda ml: self._systore_physical_type(ml) == physical_type and self._systore_ml_qty(ml) > 0)
        return result

    @api.model
    def _systore_prior_invoiced_qty(self, aml, order_base=''):
        """Cantidad de la misma operación ya consumida por facturas anteriores.

        Se prioriza el vínculo nativo `sale_line_ids`; si no existe, se usa Orden base + SKU
        como fallback, replicando la conciliación que se hacía en Excel.
        """
        AML = self.env['account.move.line'].sudo()
        move = aml.move_id
        domain = [
            ('id', '!=', aml.id),
            ('company_id', '=', aml.company_id.id),
            ('move_id.state', '=', 'posted'),
            ('move_id.move_type', '=', move.move_type),
            ('product_id', '=', aml.product_id.id),
        ]
        if 'display_type' in AML._fields:
            domain.append(('display_type', '=', 'product'))
        if 'sale_line_ids' in aml._fields and aml.sale_line_ids:
            domain.append(('sale_line_ids', 'in', aml.sale_line_ids.ids))
        elif order_base:
            domain.append(('move_id.invoice_origin', 'ilike', order_base))
        else:
            return 0.0

        current_date = move.invoice_date or move.date
        previous = AML.search(domain)
        previous = previous.filtered(lambda line:
            ((line.move_id.invoice_date or line.move_id.date) < current_date) or
            ((line.move_id.invoice_date or line.move_id.date) == current_date and
             (line.move_id.id, line.id) < (move.id, aml.id))
        )
        return sum(abs(line.quantity or 0.0) for line in previous)

    @api.model
    def _systore_allocate_invoice_qty(self, aml, order_base):
        """Asigna únicamente las piezas de esta factura a los lotes físicos, en FIFO.

        La factura es la autoridad de cantidad. Los movimientos solo determinan de qué lotes
        provienen esas piezas. Las cantidades facturadas previamente se saltan para no duplicar
        entregas históricas de una misma orden de venta.
        """
        target_qty = abs(aml.quantity or 0.0)
        if not target_qty:
            return [], 0.0

        physical_type = 'return' if aml.move_id.move_type == 'out_refund' else 'sale'
        stock_lines = self._systore_find_stock_lines(aml, order_base, physical_type=physical_type)
        if not stock_lines:
            return [], 0.0

        skip_qty = self._systore_prior_invoiced_qty(aml, order_base)
        remaining = target_qty
        allocations = []

        for ml in stock_lines:
            available = abs(self._systore_ml_qty(ml))
            if not available:
                continue
            if skip_qty >= available - 1e-9:
                skip_qty -= available
                continue
            if skip_qty > 0:
                available -= skip_qty
                skip_qty = 0.0
            take = min(available, remaining)
            if take > 1e-9:
                allocations.append((ml, take))
                remaining -= take
            if remaining <= 1e-9:
                break

        return allocations, target_qty - remaining

    @api.model
    def _systore_manual_cost_for_lot(self, product, lot, company):
        if not product or not lot or not company:
            return self.env['systore.manual.cost']
        return self.env['systore.manual.cost'].sudo().search([
            ('company_id', '=', company.id),
            ('product_id', '=', product.id),
            ('lot_id', '=', lot.id),
        ], limit=1)

    @api.model
    def _systore_purchase_for_lot(self, product, lot, company):
        if not lot or not lot.name:
            return (False, False, False, 0.0, False, '')
        PO = self.env['purchase.order'].sudo()
        POL = self.env['purchase.order.line'].sudo()
        po = PO.search([('name', '=', lot.name), ('company_id', '=', company.id)], limit=1)
        if not po:
            return (False, False, False, 0.0, False, _('No se encontró OC con nombre = lote %s') % lot.name)

        lookup_product = product
        discount_factor = 1.0
        tmpl = product.product_tmpl_id
        if 'systore_is_open_box' in tmpl._fields and tmpl.systore_is_open_box:
            origin_sku = (tmpl.systore_open_box_origin_sku or '').strip() if 'systore_open_box_origin_sku' in tmpl._fields else ''
            if origin_sku:
                origin_product = self.env['product.product'].sudo().with_context(active_test=False).search([
                    ('default_code', '=', origin_sku),
                    ('company_id', 'in', [company.id, False]),
                ], limit=1)
                if origin_product:
                    lookup_product = origin_product
                    discount_factor = 0.85

        pol = POL.search([('order_id', '=', po.id), ('product_id', '=', lookup_product.id)], limit=1)
        if not pol:
            return (po, False, po.currency_id, 0.0, po.partner_id, _('No se encontró línea de OC para el SKU'))
        return (po, pol, pol.currency_id or po.currency_id, (pol.price_unit or 0.0) * discount_factor, po.partner_id, '')

    @api.model
    def _systore_field_display(self, record, field_name):
        """Devuelve un valor legible de un campo Studio sin asumir su tipo."""
        if not record or field_name not in record._fields:
            return ''
        value = record[field_name]
        field = record._fields[field_name]
        if not value:
            return ''
        if field.type == 'many2one':
            return value.display_name or ''
        if field.type in ('many2many', 'one2many'):
            return ', '.join(value.mapped('display_name'))
        if field.type == 'selection':
            selection = field._description_selection(record.env)
            return dict(selection).get(value, value)
        return str(value)

    @api.model
    def _systore_sale_context(self, aml, ml=None, order_base=''):
        """Obtiene línea/pedido de venta, priorizando la relación del movimiento físico."""
        sale_line = self.env['sale.order.line']
        if ml and ml.move_id and 'sale_line_id' in ml.move_id._fields and ml.move_id.sale_line_id:
            sale_line = ml.move_id.sale_line_id
        elif 'sale_line_ids' in aml._fields and aml.sale_line_ids:
            sale_line = aml.sale_line_ids[:1]

        sale_order = sale_line.order_id if sale_line else self.env['sale.order']
        if not sale_order and order_base:
            # Fallback para instalaciones donde la factura perdió el enlace nativo a sale.order.line.
            sale_order = self.env['sale.order'].sudo().search([
                ('company_id', '=', aml.company_id.id),
                '|', ('name', 'ilike', order_base), ('client_order_ref', 'ilike', order_base),
            ], limit=1)
        return sale_line, sale_order

    @api.model
    def rebuild_range(self, date_from, date_to, company=None):
        if not self.env.su:
            raise UserError(_('Usa el asistente Actualizar reporte para reconstruir el periodo.'))
        company = company or self.env.company
        previous = self.search([
            ('company_id', '=', company.id),
            ('invoice_date', '>=', date_from),
            ('invoice_date', '<=', date_to),
        ])
        previous_order_ids = previous.sale_order_id.ids
        previous.unlink()

        AML = self.env['account.move.line'].sudo()
        domain = [
            ('company_id', '=', company.id),
            ('move_id.state', '=', 'posted'),
            ('move_id.move_type', 'in', ['out_invoice', 'out_refund']),
            # RINV se filtra después de la búsqueda: únicamente 402.01.10 (Mayoreo)
            # participa en esta fase como devolución en tránsito y efectiva simultáneamente.
            ('move_id.invoice_date', '>=', date_from),
            ('move_id.invoice_date', '<=', date_to),
            ('product_id', '!=', False),
            ('account_id.account_type', 'in', ['income', 'income_other']),
        ]
        if 'display_type' in AML._fields:
            domain.append(('display_type', '=', 'product'))
        lines = AML.search(domain, order='move_id, id')
        return self._rebuild_from_aml_lines(lines, company, previous_order_ids)

    @api.model
    def _rebuild_from_aml_lines(self, lines, company, previous_order_ids=()):
        """Reconstruye únicamente las líneas de factura fuente recibidas.

        Este helper permite reutilizar exactamente la misma lógica tanto para una
        reconstrucción por rango como para la acción masiva sobre registros filtrados.
        """
        builder = self.with_context(systore_rebuild=True)
        created = 0

        for aml in lines:
            move_name_upper = ((aml.move_id.name or '') + ' ' + (aml.move_id.ref or '')).upper()
            is_rinv = 'RINV' in move_name_upper
            is_wholesale_rinv = is_rinv and (aml.account_id.code or '').strip() == '402.01.10'
            # Marketplace/otros RINV continúan reservados para el futuro reporte de devolución efectiva.
            if is_rinv and not is_wholesale_rinv:
                continue
            move = aml.move_id
            order_base = self._systore_order_base(move.invoice_origin)
            sku = aml.product_id.default_code or ''
            invoice_match_code = '%s%s' % (order_base, sku)
            allocations, allocated_invoice_qty = self._systore_allocate_invoice_qty(aml, order_base)
            inv_qty = abs(aml.quantity or 0.0)
            accounting_amount = (aml.credit or 0.0) - (aml.debit or 0.0)

            if not allocations:
                fallback_sale_line, fallback_sale_order = self._systore_sale_context(aml, order_base=order_base)
                builder.create({
                    'company_id': company.id,
                    'invoice_date': move.invoice_date or move.date,
                    'invoice_id': move.id,
                    'invoice_line_id': aml.id,
                    'move_name': move.name,
                    'invoice_origin': move.invoice_origin,
                    'sale_origin': move.invoice_origin or (fallback_sale_order.name if fallback_sale_order else ''),
                    'order_base': order_base,
                    'ref': move.ref,
                    'account_id': aml.account_id.id,
                    'partner_id': move.partner_id.id,
                    'customer_contact_id': ((fallback_sale_order.partner_shipping_id.id if fallback_sale_order and fallback_sale_order.partner_shipping_id else False) or (move.partner_shipping_id.id if getattr(move, 'partner_shipping_id', False) else move.partner_id.id)),
                    'sale_order_id': fallback_sale_order.id if fallback_sale_order else False,
                    'salesperson_id': (fallback_sale_order.user_id.id if fallback_sale_order and fallback_sale_order.user_id else (move.invoice_user_id.id if getattr(move, 'invoice_user_id', False) else False)),
                    'analytic_role': 'transit_return' if is_wholesale_rinv else 'sale',
                    'sale_order_line_id': fallback_sale_line.id if fallback_sale_line else False,
                    'marketplace_order_number': self._systore_field_display(fallback_sale_order, 'x_studio_nmero_de_orden_mkp'),
                    'product_id': aml.product_id.id,
                    'sku': sku,
                    'product_name': aml.product_id.name,
                    'invoice_quantity': aml.quantity,
                    'matched_quantity': 0.0,
                    'invoice_credit': aml.credit,
                    'invoice_debit': aml.debit,
                    'accounting_amount': accounting_amount,
                    'allocated_sale_amount': accounting_amount,
                    'invoice_match_code': invoice_match_code,
                    'physical_move_type': 'none',
                    'reconciliation_state': 'no_stock',
                    'note': _('No se encontró movimiento físico por relación nativa ni por Orden base + SKU.'),
                })
                created += 1
                continue

            qty_basis = inv_qty or allocated_invoice_qty or 1.0
            qty_is_complete = abs(allocated_invoice_qty - inv_qty) <= 0.0001
            for ml, matched_qty in allocations:
                physical_type = self._systore_physical_type(ml)
                sale_line, sale_order = self._systore_sale_context(aml, ml=ml, order_base=order_base)
                sale_origin = (ml.picking_id.origin if ml.picking_id else False) or (ml.move_id.origin if ml.move_id else False) or move.invoice_origin or (sale_order.name if sale_order else '')
                signed_qty = -matched_qty if aml.move_id.move_type == 'out_refund' else matched_qty
                lot = ml.lot_id
                po, pol, po_currency, po_unit_cost, vendor, cost_note = self._systore_purchase_for_lot(aml.product_id, lot, company)

                company_unit_cost = 0.0
                cost_source = 'none'
                manual_cost = self.env['systore.manual.cost']
                if po_unit_cost and po_currency:
                    conversion_date = (po.date_order.date() if po and po.date_order else (move.invoice_date or fields.Date.today()))
                    company_unit_cost = po_currency._convert(po_unit_cost, company.currency_id, company, conversion_date)
                    cost_source = 'purchase'
                else:
                    manual_cost = self._systore_manual_cost_for_lot(aml.product_id, lot, company)
                    if manual_cost and manual_cost.unit_cost > 0:
                        company_unit_cost = manual_cost.unit_cost
                        cost_source = 'manual'
                        cost_note = ((cost_note + ' ') if cost_note else '') + _('Costo manual de respaldo aplicado.')
                allocated_cost = company_unit_cost * signed_qty
                allocated_sale = accounting_amount * (matched_qty / qty_basis) if qty_basis else 0.0

                state = 'ok'
                note = cost_note
                if not lot:
                    state = 'no_stock'
                    note = _('Movimiento sin lote.')
                elif not company_unit_cost:
                    if not po:
                        state = 'no_purchase'
                    else:
                        state = 'no_cost'
                elif not qty_is_complete:
                    state = 'qty_diff'
                    note = (note + ' ' if note else '') + _('No fue posible conciliar todas las piezas facturadas con movimientos físicos disponibles.')

                builder.create({
                    'company_id': company.id,
                    'invoice_date': move.invoice_date or move.date,
                    'invoice_id': move.id,
                    'invoice_line_id': aml.id,
                    'move_name': move.name,
                    'invoice_origin': move.invoice_origin,
                    'sale_origin': sale_origin,
                    'order_base': order_base,
                    'ref': move.ref,
                    'account_id': aml.account_id.id,
                    'partner_id': move.partner_id.id,
                    'customer_contact_id': ((sale_order.partner_shipping_id.id if sale_order and sale_order.partner_shipping_id else False) or (move.partner_shipping_id.id if getattr(move, 'partner_shipping_id', False) else move.partner_id.id)),
                    'product_id': aml.product_id.id,
                    'sku': sku,
                    'product_name': aml.product_id.name,
                    'invoice_quantity': aml.quantity,
                    'matched_quantity': signed_qty,
                    'invoice_credit': aml.credit,
                    'invoice_debit': aml.debit,
                    'accounting_amount': accounting_amount,
                    'allocated_sale_amount': allocated_sale,
                    'sale_order_id': sale_order.id if sale_order else False,
                    'salesperson_id': (sale_order.user_id.id if sale_order and sale_order.user_id else (move.invoice_user_id.id if getattr(move, 'invoice_user_id', False) else False)),
                    'analytic_role': 'transit_return' if is_wholesale_rinv else 'sale',
                    'sale_order_line_id': sale_line.id if sale_line else False,
                    'marketplace_order_number': self._systore_field_display(sale_order, 'x_studio_nmero_de_orden_mkp'),
                    'stock_move_line_id': ml.id,
                    'picking_id': ml.picking_id.id if ml.picking_id else False,
                    'movement_date': ml.date,
                    'location_id': ml.location_id.id,
                    'location_dest_id': ml.location_dest_id.id,
                    'physical_move_type': physical_type,
                    'lot_id': lot.id if lot else False,
                    'lot_name': lot.name if lot else '',
                    'invoice_match_code': invoice_match_code,
                    'cost_match_code': '%s%s' % ((lot.name if lot else ''), sku),
                    'purchase_order_id': po.id if po else False,
                    'purchase_order_line_id': pol.id if pol else False,
                    'vendor_id': vendor.id if vendor else False,
                    'purchase_date': po.date_order if po else False,
                    'purchase_currency_id': po_currency.id if po_currency else company.currency_id.id,
                    'purchase_unit_cost': po_unit_cost,
                    'unit_cost_company': company_unit_cost,
                    'cost_source': cost_source,
                    'manual_cost_id': manual_cost.id if manual_cost else False,
                    'allocated_cost': allocated_cost,
                    'reconciliation_state': state,
                    'note': note,
                })
                created += 1

                # Una factura con contrapartida 106.xx Tránsito forma parte primero de la
                # venta bruta. Se agrega una segunda línea analítica negativa para descontarla
                # como devolución en tránsito y obtener la venta neta sin perder la venta original.
                transit_account = self._systore_transit_counterpart(move)
                if transit_account and not is_wholesale_rinv:
                    transit_vals = {
                        'company_id': company.id, 'invoice_date': move.invoice_date or move.date,
                        'invoice_id': move.id, 'invoice_line_id': aml.id, 'move_name': move.name,
                        'invoice_origin': move.invoice_origin, 'sale_origin': sale_origin, 'order_base': order_base,
                        'ref': move.ref, 'account_id': aml.account_id.id, 'partner_id': move.partner_id.id,
                        'customer_contact_id': ((sale_order.partner_shipping_id.id if sale_order and sale_order.partner_shipping_id else False) or (move.partner_shipping_id.id if getattr(move, 'partner_shipping_id', False) else move.partner_id.id)),
                        'product_id': aml.product_id.id, 'sku': sku, 'product_name': aml.product_id.name,
                        'invoice_quantity': -abs(aml.quantity or 0.0), 'matched_quantity': -abs(matched_qty),
                        'invoice_credit': 0.0, 'invoice_debit': abs(allocated_sale),
                        'accounting_amount': -abs(accounting_amount), 'allocated_sale_amount': -abs(allocated_sale),
                        'sale_order_id': sale_order.id if sale_order else False,
                        'salesperson_id': (sale_order.user_id.id if sale_order and sale_order.user_id else (move.invoice_user_id.id if getattr(move, 'invoice_user_id', False) else False)),
                        'analytic_role': 'transit_return',
                        'sale_order_line_id': sale_line.id if sale_line else False,
                        'marketplace_order_number': self._systore_field_display(sale_order, 'x_studio_nmero_de_orden_mkp'),
                        # NULL evita colisión de la restricción única y conserva lote/picking como trazabilidad.
                        'stock_move_line_id': False, 'picking_id': ml.picking_id.id if ml.picking_id else False,
                        'movement_date': ml.date, 'location_id': ml.location_id.id, 'location_dest_id': ml.location_dest_id.id,
                        'physical_move_type': physical_type, 'lot_id': lot.id if lot else False, 'lot_name': lot.name if lot else '',
                        'invoice_match_code': invoice_match_code, 'cost_match_code': '%s%s' % ((lot.name if lot else ''), sku),
                        'purchase_order_id': po.id if po else False, 'purchase_order_line_id': pol.id if pol else False,
                        'vendor_id': vendor.id if vendor else False, 'purchase_date': po.date_order if po else False,
                        'purchase_currency_id': po_currency.id if po_currency else company.currency_id.id,
                        'purchase_unit_cost': po_unit_cost, 'unit_cost_company': company_unit_cost,
                        'cost_source': cost_source, 'manual_cost_id': manual_cost.id if manual_cost else False,
                        'allocated_cost': -abs(company_unit_cost * matched_qty), 'reconciliation_state': state,
                        'note': _('Línea negativa generada por contrapartida de Tránsito: %s') % transit_account.display_name,
                    }
                    builder.create(transit_vals)
                    created += 1
        rebuilt = self.sudo().search([('invoice_line_id', 'in', lines.ids)])
        order_ids = set(previous_order_ids).union(rebuilt.sale_order_id.ids)
        self._sync_collection_orders(order_ids, extra_rows=rebuilt.filtered(lambda row: not row.sale_order_id))
        return created

    @api.model
    def action_import_costs(self, *args, **kwargs):
        """Abre el wizard específico para importar costos manuales por ID de línea."""
        if not self.env.user.has_group('systore_sales_cost_analytics.group_systore_analytics_manager'):
            raise UserError(_('Solo un Administrador de Analítica de ventas puede importar costos.'))
        return self.env.ref('systore_sales_cost_analytics.action_systore_sales_cost_import_wizard').read()[0]

    @api.model
    def action_rebuild_filtered_lines(self):
        """Reconstruye las líneas fuente representadas por el filtro/selección actual.

        Desde una acción de lista Odoo se prioriza ``active_domain`` (todos los
        registros que cumplen los filtros). Si no está disponible, se usan los
        registros seleccionados. Se reconstruye la línea de factura completa para
        conservar correctamente sus lotes y la línea negativa de Tránsito.
        """
        if not self.env.user.has_group('systore_sales_cost_analytics.group_systore_analytics_manager'):
            raise UserError(_('Solo un Administrador de Analítica de ventas puede reconstruir líneas.'))

        ctx = self.env.context
        active_domain = ctx.get('active_domain')
        if isinstance(active_domain, str):
            active_domain = safe_eval(active_domain)
        active_ids = ctx.get('active_ids') or []

        if active_domain:
            records = self.search(active_domain)
        elif active_ids:
            records = self.browse(active_ids).exists()
        else:
            raise UserError(_('Aplica un filtro o selecciona al menos una línea antes de ejecutar esta acción.'))

        invoice_line_ids = records.mapped('invoice_line_id').ids
        if not invoice_line_ids:
            raise UserError(_('Las líneas filtradas no tienen una línea de factura fuente que pueda reconstruirse.'))

        AML = self.env['account.move.line'].sudo()
        source_lines = AML.browse(invoice_line_ids).exists().filtered(lambda line:
            line.move_id.state == 'posted' and
            line.move_id.move_type in ('out_invoice', 'out_refund') and
            bool(line.product_id) and
            line.account_id.account_type in ('income', 'income_other')
        )
        if not source_lines:
            raise UserError(_('No se encontraron líneas contables válidas para reconstruir.'))

        # Borrar todas las líneas analíticas generadas por esas líneas de factura,
        # incluso si el filtro solo mostraba uno de sus lotes. Así no quedan duplicados.
        previous = self.sudo().search([('invoice_line_id', 'in', source_lines.ids)])
        previous_order_ids = defaultdict(list)
        for order in previous.sale_order_id:
            previous_order_ids[order.company_id.id].append(order.id)
        previous.unlink()

        created = 0
        for company in source_lines.mapped('company_id'):
            company_lines = source_lines.filtered(lambda line: line.company_id == company).sorted(key=lambda line: (line.move_id.id, line.id))
            created += self.sudo()._rebuild_from_aml_lines(
                company_lines, company, previous_order_ids[company.id]
            )

        action = self.env.ref('systore_sales_cost_analytics.action_systore_sales_cost_line').read()[0]
        action['domain'] = [('invoice_line_id', 'in', source_lines.ids)]
        action['context'] = {'search_default_group_account_type': 0}
        return action


    @api.model_create_multi
    def create(self, vals_list):
        # Las líneas del reporte son derivadas. La creación normal queda bloqueada,
        # aunque los administradores tengan permiso Create para habilitar el importador
        # nativo de Odoo. El motor interno marca explícitamente su contexto.
        if not self.env.su or not self.env.context.get('systore_rebuild'):
            raise UserError(_(
                'No se pueden crear líneas nuevas en el Reporte consolidado. '
                'Para importar costos, actualiza registros existentes usando su ID/ID externo y el campo Costo unitario.'
            ))
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su and (set(self._collection_amount_fields) | {'commission_status'}).intersection(vals):
            raise UserError(_('Los importes se actualizan desde Cobranza.'))
        if self.env.context.get('import_file'):
            invalid = set(vals) - {'unit_cost_company'}
            if invalid:
                raise UserError(_(
                    'La importación del Reporte consolidado solo permite actualizar el campo Costo unitario. '
                    'Campos no permitidos: %s'
                ) % ', '.join(sorted(invalid)))
        if 'unit_cost_company' in vals and not self.env.context.get('systore_manual_cost_sync'):
            if not self.env.user.has_group('systore_sales_cost_analytics.group_systore_analytics_manager'):
                raise UserError(_('Solo un Administrador de Analítica de ventas puede asignar costos manuales.'))
            new_cost = float(vals.get('unit_cost_company') or 0.0)
            if new_cost <= 0:
                raise UserError(_('El costo manual debe ser mayor que cero.'))
            ManualCost = self.env['systore.manual.cost'].sudo()
            for rec in self:
                if rec.purchase_order_line_id:
                    raise UserError(_('Este registro ya tiene un costo proveniente de una Orden de compra. No se puede sobrescribir manualmente.'))
                if not rec.lot_id or not rec.product_id:
                    raise UserError(_('Para asignar un costo manual el registro debe tener Producto y Lote.'))
                manual = ManualCost.search([
                    ('company_id', '=', rec.company_id.id),
                    ('product_id', '=', rec.product_id.id),
                    ('lot_id', '=', rec.lot_id.id),
                ], limit=1)
                mvals = {
                    'unit_cost': new_cost,
                    'assigned_by_id': self.env.user.id,
                    'assigned_at': fields.Datetime.now(),
                }
                if manual:
                    manual.write(mvals)
                else:
                    manual = ManualCost.create({
                        **mvals,
                        'company_id': rec.company_id.id,
                        'product_id': rec.product_id.id,
                        'lot_id': rec.lot_id.id,
                    })
                related = self.search([
                    ('company_id', '=', rec.company_id.id),
                    ('product_id', '=', rec.product_id.id),
                    ('lot_id', '=', rec.lot_id.id),
                    ('purchase_order_line_id', '=', False),
                ])
                for line in related:
                    note = line.note or ''
                    manual_note = _('Costo manual asignado por %s.') % self.env.user.display_name
                    if manual_note not in note:
                        note = (note + ' ' + manual_note).strip()
                    super(SystoreSalesCostLine, line.with_context(systore_manual_cost_sync=True)).write({
                        'unit_cost_company': new_cost,
                        'cost_source': 'manual',
                        'manual_cost_id': manual.id,
                        'allocated_cost': new_cost * (line.matched_quantity or 0.0),
                        'reconciliation_state': 'ok' if line.lot_id and line.reconciliation_state in ('no_purchase', 'no_cost') else line.reconciliation_state,
                        'note': note,
                    })
            vals = dict(vals)
            vals.pop('unit_cost_company', None)
            if not vals:
                return True
        return super().write(vals)

    @api.model
    def _systore_user_access_domain(self):
        user = self.env.user
        if user.has_group('systore_sales_cost_analytics.group_systore_analytics_manager') or user.systore_analytics_full_access:
            return []
        if not user.systore_analytics_enabled:
            return [('id', '=', 0)]
        domain = []
        if user.systore_analytics_channel_ids:
            domain.append(('sales_channel_id', 'in', user.systore_analytics_channel_ids.ids))
        if user.systore_analytics_account_ids:
            domain.append(('account_id', 'in', user.systore_analytics_account_ids.ids))
        if user.systore_analytics_salesperson_ids:
            domain.append(('salesperson_id', 'in', user.systore_analytics_salesperson_ids.ids))
        # Un acceso limitado sin dimensiones configuradas no concede datos por seguridad.
        if not domain:
            return [('id', '=', 0)]
        return domain

    @api.model
    def _systore_dashboard_order_domain(self, query):
        references = dict.fromkeys(re.split(r'[\s,;]+', (query or '').strip()))
        order_fields = ('sale_order_id.name', 'order_base', 'invoice_origin', 'sale_origin', 'marketplace_order_number')
        domains = []
        for reference in filter(None, references):
            term = reference.replace('\\', '\\\\').replace('%', r'\%').replace('_', r'\_')
            domains.extend([[(field, 'ilike', term)] for field in order_fields])
        return expression.OR(domains) if domains else []

    @api.model
    def get_dashboard_data(self, filters=None):
        """Devuelve los datos agregados del primer tablero Systore.

        Venta/Devolución en tránsito se determina por la póliza de la factura. Si entre sus
        apuntes existe una contrapartida 106.xx cuyo nombre contiene Tránsito, la operación
        se considera devolución en tránsito. Las notas de crédito RINV (devolución efectiva)
        se excluyen salvo Mayoreo: RINV contabilizado en 402.01.10 se incorpora como
        devolución en tránsito y devolución efectiva a la vez.
        """
        filters = filters or {}
        today = fields.Date.context_today(self)
        date_from = filters.get('date_from') or today.replace(day=1)
        date_to = filters.get('date_to') or today
        if isinstance(date_from, str):
            date_from = fields.Date.from_string(date_from)
        if isinstance(date_to, str):
            date_to = fields.Date.from_string(date_to)

        creation_date_from = filters.get('creation_date_from') or False
        creation_date_to = filters.get('creation_date_to') or False
        if isinstance(creation_date_from, str):
            creation_date_from = fields.Date.from_string(creation_date_from)
        if isinstance(creation_date_to, str):
            creation_date_to = fields.Date.from_string(creation_date_to)

        base_domain = [
            ('company_id', '=', self.env.company.id),
            ('invoice_date', '>=', date_from),
            ('invoice_date', '<=', date_to),
        ]
        domain = list(base_domain) + self._systore_user_access_domain()
        if creation_date_from:
            domain.append((
                'sale_order_creation_date', '>=',
                fields.Datetime.to_string(datetime.combine(creation_date_from, time.min)),
            ))
        if creation_date_to:
            domain.append((
                'sale_order_creation_date', '<',
                fields.Datetime.to_string(datetime.combine(creation_date_to + timedelta(days=1), time.min)),
            ))
        order_domain = self._systore_dashboard_order_domain(filters.get('order_search'))
        domain += order_domain
        sale_states = filters.get('sale_state') or []
        if isinstance(sale_states, str):
            sale_states = [sale_states] if sale_states else []
        sale_states = [value for value in sale_states if value in ('sale', 'return')]
        if sale_states:
            domain.append(('sale_state', 'in', sale_states))

        sales_channels = filters.get('sales_channel') or []
        if isinstance(sales_channels, str):
            sales_channels = [sales_channels] if sales_channels else []
        if sales_channels:
            domain.append(('sales_channel', 'in', sales_channels))

        product_conditions = filters.get('product_condition') or []
        if isinstance(product_conditions, str):
            product_conditions = [product_conditions] if product_conditions else []
        product_conditions = [value for value in product_conditions if value in ('line', 'open_box')]
        if product_conditions:
            domain.append(('product_condition', 'in', product_conditions))

        for field_name in ('account_id', 'partner_id', 'product_id', 'vendor_id', 'salesperson_id'):
            values = filters.get(field_name) or []
            if not isinstance(values, (list, tuple)):
                values = [values] if values else []
            values = [int(value) for value in values if value]
            if values:
                domain.append((field_name, 'in', values))

        records = self.search(domain, order='invoice_date, id')
        option_records = self.search(list(base_domain) + self._systore_user_access_domain())

        metrics = {
            'gross_sales': 0.0, 'returns': 0.0, 'sale_cost': 0.0, 'return_cost': 0.0,
            'commission_total': 0.0, 'merchandise_sale_cost': 0.0, 'sale_pieces': 0.0, 'return_pieces': 0.0, 'issues': 0, 'total_lines': len(records),
        }
        collection_totals = dict.fromkeys(self._collection_amount_fields, 0.0)
        metrics['collection_expense'] = 0.0
        trend = defaultdict(lambda: {'sales': 0.0, 'returns': 0.0, 'sale_cost': 0.0, 'return_cost': 0.0})
        channels = defaultdict(lambda: self._systore_dashboard_bucket())
        products = defaultdict(lambda: self._systore_dashboard_bucket())
        vendors = defaultdict(lambda: self._systore_dashboard_bucket())
        customers = defaultdict(lambda: self._systore_dashboard_bucket())
        categories = defaultdict(lambda: self._systore_dashboard_bucket())
        conditions = defaultdict(lambda: self._systore_dashboard_bucket())
        reconciliation = defaultdict(int)

        for rec in records:
            amount = abs(rec.allocated_sale_amount or 0.0)
            cost = abs(rec.total_cost or 0.0)
            pieces = abs(rec.matched_quantity or 0.0)
            is_return = rec.sale_state == 'return'
            if not is_return:
                # Killer es un ingreso adicional pagado por el pedido.
                amount += rec.killer_amount
                dashboard_expense = (
                    rec.commission_amount
                    + rec.collection_tax_amount
                    + rec.collection_shipping_amount
                    + rec.other_commission_amount
                    + rec.killer_commission_amount
                )
                metrics['merchandise_sale_cost'] += cost
                metrics['commission_total'] += dashboard_expense
                for amount_field in collection_totals:
                    collection_totals[amount_field] += rec[amount_field]
                metrics['collection_expense'] += dashboard_expense
                cost += dashboard_expense
            if is_return:
                metrics['returns'] += amount
                metrics['return_cost'] += cost
                metrics['return_pieces'] += pieces
            else:
                metrics['gross_sales'] += amount
                metrics['sale_cost'] += cost
                metrics['sale_pieces'] += pieces
            if rec.reconciliation_state != 'ok':
                metrics['issues'] += 1
            reconciliation[rec.reconciliation_state or 'unknown'] += 1

            day = fields.Date.to_string(rec.invoice_date) if rec.invoice_date else ''
            if day:
                if is_return:
                    trend[day]['returns'] += amount
                    trend[day]['return_cost'] += cost
                else:
                    trend[day]['sales'] += amount
                    trend[day]['sale_cost'] += cost

            channel_key = rec.sales_channel or 'Sin canal'
            product_key = rec.product_id.id or 0
            vendor_key = rec.vendor_id.id or 0
            customer_key = rec.partner_id.id or 0
            category_key = rec.product_category_id.id or 0
            condition_key = rec.product_condition or 'line'
            self._systore_add_dashboard_bucket(channels[channel_key], amount, cost, pieces, is_return)
            self._systore_add_dashboard_bucket(products[product_key], amount, cost, pieces, is_return)
            self._systore_add_dashboard_bucket(vendors[vendor_key], amount, cost, pieces, is_return)
            self._systore_add_dashboard_bucket(customers[customer_key], amount, cost, pieces, is_return)
            self._systore_add_dashboard_bucket(categories[category_key], amount, cost, pieces, is_return)
            self._systore_add_dashboard_bucket(conditions[condition_key], amount, cost, pieces, is_return)

        gross_profit = metrics['gross_sales'] - metrics['merchandise_sale_cost']
        gross_margin = gross_profit / metrics['gross_sales'] if metrics['gross_sales'] else 0.0
        net_sales = metrics['gross_sales'] - metrics['returns']
        merchandise_net_cost = metrics['merchandise_sale_cost'] - metrics['return_cost']
        profit_before_commissions = net_sales - merchandise_net_cost
        margin_before_commissions = profit_before_commissions / net_sales if net_sales else 0.0
        net_cost = metrics['sale_cost'] - metrics['return_cost']
        net_profit = net_sales - net_cost
        net_margin = net_profit / net_sales if net_sales else 0.0
        net_pieces = metrics['sale_pieces'] - metrics['return_pieces']
        return_rate = metrics['returns'] / metrics['gross_sales'] if metrics['gross_sales'] else 0.0
        reconciliation_rate = ((metrics['total_lines'] - metrics['issues']) / metrics['total_lines']) if metrics['total_lines'] else 1.0

        trend_rows = []
        for day in sorted(trend):
            vals = trend[day]
            day_net_sales = vals['sales'] - vals['returns']
            day_net_cost = vals['sale_cost'] - vals['return_cost']
            trend_rows.append({
                'date': day,
                'label': fields.Date.from_string(day).strftime('%d/%m'),
                'gross_sales': vals['sales'],
                'returns': vals['returns'],
                'net_sales': day_net_sales,
                'net_cost': day_net_cost,
                'profit': day_net_sales - day_net_cost,
            })

        product_map = {r.id: '[%s] %s' % (r.default_code or '', r.name) if r.default_code else r.name for r in records.mapped('product_id')}
        vendor_map = {r.id: r.display_name for r in records.mapped('vendor_id')}
        customer_map = {r.id: r.display_name for r in records.mapped('partner_id')}
        category_map = {r.id: r.display_name for r in records.mapped('product_category_id')}
        condition_labels = dict(self._fields['product_condition']._description_selection(self.env))

        channel_rows = self._systore_dashboard_rows(channels, lambda key: key, lambda key: [('sales_channel', '=', key)] if key != 'Sin canal' else [('sales_channel', 'in', [False, ''])])
        product_rows = self._systore_dashboard_rows(products, lambda key: product_map.get(key, 'Sin producto'), lambda key: [('product_id', '=', key)] if key else [('product_id', '=', False)])
        vendor_rows = self._systore_dashboard_rows(vendors, lambda key: vendor_map.get(key, 'Sin proveedor'), lambda key: [('vendor_id', '=', key)] if key else [('vendor_id', '=', False)])
        customer_rows = self._systore_dashboard_rows(customers, lambda key: customer_map.get(key, 'Sin cliente'), lambda key: [('partner_id', '=', key)] if key else [('partner_id', '=', False)])
        category_rows = self._systore_dashboard_rows(categories, lambda key: category_map.get(key, 'Sin categoría'), lambda key: [('product_category_id', '=', key)] if key else [('product_category_id', '=', False)])
        condition_rows = self._systore_dashboard_rows(conditions, lambda key: condition_labels.get(key, key), lambda key: [('product_condition', '=', key)])
        def pie_set(rows):
            return {
                'sales': self._systore_dashboard_pie_rows(rows, value_field='sales'),
                'returns': self._systore_dashboard_pie_rows(rows, value_field='returns'),
                'pieces': self._systore_dashboard_pie_rows(rows, value_field='gross_pieces'),
            }

        pie_sets = {
            'channels': pie_set(channel_rows),
            'customers': pie_set(customer_rows),
            'products': pie_set(product_rows),
            'vendors': pie_set(vendor_rows),
            'categories': pie_set(category_rows),
            'conditions': pie_set(condition_rows),
        }
        # Compatibilidad con versiones previas del cliente OWL.
        return_channel_rows = [row for row in channel_rows if row['returns'] > 0]
        return_channel_rows.sort(key=lambda row: row['returns'], reverse=True)

        state_labels = dict(self._fields['reconciliation_state']._description_selection(self.env))
        reconciliation_rows = []
        for key, count in sorted(reconciliation.items(), key=lambda item: (item[0] != 'ok', -item[1])):
            reconciliation_rows.append({
                'key': key,
                'label': state_labels.get(key, key),
                'count': count,
                'rate': count / metrics['total_lines'] if metrics['total_lines'] else 0.0,
                'domain': [('reconciliation_state', '=', key)],
            })

        return {
            'currency': self.env.company.currency_id.name or 'MXN',
            'applied_filters': {
                'company_id': self.env.company.id,
                'date_from': fields.Date.to_string(date_from),
                'date_to': fields.Date.to_string(date_to),
                'creation_date_from': fields.Date.to_string(creation_date_from) if creation_date_from else '',
                'creation_date_to': fields.Date.to_string(creation_date_to) if creation_date_to else '',
                'order_domain': order_domain,
            },
            'kpis': {
                **metrics,
                'gross_profit': gross_profit,
                'gross_margin': gross_margin,
                'net_sales': net_sales,
                'sales_before_commissions': net_sales,
                'cost_before_commissions': merchandise_net_cost,
                'profit_before_commissions': profit_before_commissions,
                'margin_before_commissions': margin_before_commissions,
                'net_cost': net_cost,
                'net_profit': net_profit,
                'net_margin': net_margin,
                # Alias conservados para compatibilidad con la gráfica de evolución.
                'profit': net_profit,
                'margin': net_margin,
                'net_pieces': net_pieces,
                'return_rate': return_rate,
                'reconciliation_rate': reconciliation_rate,
            },
            'collection': collection_totals,
            'trend': trend_rows,
            'channels': channel_rows[:10],
            'products': product_rows[:10],
            'vendors': vendor_rows[:10],
            'pie_sets': pie_sets,
            'return_channels': return_channel_rows[:10],
            'reconciliation': reconciliation_rows,
            'filters': self._systore_dashboard_filter_options(option_records),
        }

    @api.model
    def _systore_dashboard_bucket(self):
        return {'sales': 0.0, 'returns': 0.0, 'sale_cost': 0.0, 'return_cost': 0.0, 'sale_pieces': 0.0, 'return_pieces': 0.0}

    @api.model
    def _systore_add_dashboard_bucket(self, bucket, amount, cost, pieces, is_return):
        if is_return:
            bucket['returns'] += amount
            bucket['return_cost'] += cost
            bucket['return_pieces'] += pieces
        else:
            bucket['sales'] += amount
            bucket['sale_cost'] += cost
            bucket['sale_pieces'] += pieces

    @api.model
    def _systore_dashboard_rows(self, buckets, label_getter, domain_getter):
        rows = []
        for key, bucket in buckets.items():
            net_sales = bucket['sales'] - bucket['returns']
            net_cost = bucket['sale_cost'] - bucket['return_cost']
            profit = net_sales - net_cost
            rows.append({
                'key': str(key),
                'label': label_getter(key) or 'Sin dato',
                'sales': bucket['sales'],
                'returns': bucket['returns'],
                'net_sales': net_sales,
                'net_cost': net_cost,
                'profit': profit,
                'margin': profit / net_sales if net_sales else 0.0,
                'pieces': bucket['sale_pieces'] - bucket['return_pieces'],
                'sale_pieces': bucket['sale_pieces'],
                'return_pieces': bucket['return_pieces'],
                'gross_pieces': bucket['sale_pieces'] + bucket['return_pieces'],
                'domain': domain_getter(key),
            })
        rows.sort(key=lambda row: row['net_sales'], reverse=True)
        return rows

    @api.model
    def _systore_dashboard_pie_rows(self, rows, limit=7, value_field='sales'):
        """Prepara una distribución positiva para pastel a partir de una medida agregada."""
        positive = [dict(row) for row in rows if (row.get(value_field) or 0.0) > 0]
        positive.sort(key=lambda row: row.get(value_field, 0.0), reverse=True)
        total = sum(row.get(value_field, 0.0) for row in positive)
        if not total:
            return []
        visible = positive[:limit]
        remainder = positive[limit:]
        result = []
        for row in visible:
            result.append({
                'key': row.get('key'),
                'label': row.get('label') or 'Sin dato',
                'value': row.get(value_field, 0.0),
                'share': row.get(value_field, 0.0) / total,
                'pieces': (row.get('return_pieces', 0.0) if value_field == 'returns' else (row.get('sale_pieces', 0.0) if value_field == 'sales' else row.get('gross_pieces', 0.0))),
                'domain': row.get('domain', []),
            })
        if remainder:
            other_value = sum(row.get(value_field, 0.0) for row in remainder)
            other_pieces = sum((row.get('return_pieces', 0.0) if value_field == 'returns' else (row.get('sale_pieces', 0.0) if value_field == 'sales' else row.get('gross_pieces', 0.0))) for row in remainder)
            details = []
            for row in remainder:
                value = row.get(value_field, 0.0)
                details.append({
                    'key': row.get('key'),
                    'label': row.get('label') or 'Sin dato',
                    'value': value,
                    'share': value / total,
                    'other_share': value / other_value if other_value else 0.0,
                    'pieces': (row.get('return_pieces', 0.0) if value_field == 'returns' else (row.get('sale_pieces', 0.0) if value_field == 'sales' else row.get('gross_pieces', 0.0))),
                    'domain': row.get('domain', []),
                })
            result.append({
                'key': '__other__',
                'label': 'Otros',
                'value': other_value,
                'share': other_value / total,
                'pieces': other_pieces,
                'domain': [],
                'details': details,
            })
        return result

    @api.model
    def _systore_dashboard_filter_options(self, records):
        def m2o_options(recs):
            return [{'id': rec.id, 'name': rec.display_name} for rec in recs.sorted(lambda r: (r.display_name or '').lower())]

        channels = sorted(set(filter(None, records.mapped('sales_channel'))))
        products = records.mapped('product_id')
        product_options = []
        for product in products.sorted(lambda r: ((r.default_code or ''), (r.name or ''))):
            label = '[%s] %s' % (product.default_code, product.name) if product.default_code else product.name
            product_options.append({'id': product.id, 'name': label})
        return {
            'sales_channels': channels,
            'accounts': m2o_options(records.mapped('account_id')),
            'partners': m2o_options(records.mapped('partner_id')),
            'products': product_options,
            'vendors': m2o_options(records.mapped('vendor_id')),
            'salespersons': m2o_options(records.mapped('salesperson_id')),
        }

