from odoo import Command, api, fields, models, _
from odoo.exceptions import UserError, ValidationError

PAYMENT_JOURNALS = ("bank", "cash", "credit")
ENTRY_JOURNALS = ("general", "sale", "purchase")
COLLECTION_JOURNALS = PAYMENT_JOURNALS + ENTRY_JOURNALS


class SystoreCollection(models.Model):
    _name = "systore.collection"
    _description = "Configuración de cobro automático"
    _check_company_auto = True

    name = fields.Char(string="Nombre", required=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    partner_id = fields.Many2one(
        "res.partner", string="Automático para el cliente", check_company=True, ondelete="restrict",
        help="Todas las facturas de esta dirección exacta se cobrarán al publicar. "
             "Deje vacío para elegir la configuración manualmente.",
    )
    journal_id = fields.Many2one(
        "account.journal", string="Diario de cobros", required=True, check_company=True,
        domain=f"[('company_id', '=', company_id), ('type', 'in', {list(COLLECTION_JOURNALS)})]",
    )
    account_id = fields.Many2one(
        "account.account", string="Cuenta de fondos", required=True, check_company=True,
        domain=[("deprecated", "=", False), ("account_type", "in", ["asset_cash", "asset_current"])],
    )

    _sql_constraints = [
        ("customer_company", "unique(company_id, partner_id)",
         "Ya existe una configuración para este cliente en la compañía. Revise también las archivadas."),
    ]

    @api.constrains("account_id", "journal_id", "company_id")
    def _check_setup(self):
        for config in self:
            journal = config.journal_id
            account = config.account_id
            if (not journal.active or journal.company_id != config.company_id
                    or journal.type not in COLLECTION_JOURNALS):
                raise ValidationError(_("Seleccione un diario de cobros activo de la compañía."))
            if account.deprecated or account.account_type not in ("asset_cash", "asset_current"):
                raise ValidationError(_("Seleccione una cuenta vigente de banco, efectivo o activo circulante."))
            if journal.type in PAYMENT_JOURNALS and not config._manual_method():
                raise ValidationError(_("El diario debe estar activo y tener habilitado el cobro manual."))

    def _manual_method(self):
        return self.journal_id.inbound_payment_method_line_ids.filtered(lambda m: m.code == "manual")[:1]


def collection_field():
    return fields.Many2one(
        "systore.collection", string="Cobro automático", check_company=True, copy=False,
        ondelete="restrict", domain="[('company_id', '=', company_id)]",
        help="Use solo para fondos recibidos. Si se deja vacío se buscará la regla del cliente al publicar.",
    )


class SaleOrder(models.Model):
    _inherit = "sale.order"

    systore_collection_id = collection_field()

    def _prepare_invoice(self):
        vals = super()._prepare_invoice()
        vals["systore_collection_id"] = self.systore_collection_id.id
        return vals

    def _get_invoice_grouping_keys(self):
        return super()._get_invoice_grouping_keys() + ["systore_collection_id"]


class AccountPayment(models.Model):
    _inherit = "account.payment"

    systore_invoice_id = fields.Many2one(
        "account.move", string="Factura de cobro automático", check_company=True,
        readonly=True, copy=False, ondelete="restrict",
    )
    systore_funds_id = fields.Many2one(
        "account.account", check_company=True, readonly=True, copy=False, ondelete="restrict",
    )
    _sql_constraints = [
        ("unique_auto_invoice", "unique(systore_invoice_id)", "La factura ya tiene un cobro automático."),
    ]

    @api.depends("payment_method_line_id", "systore_funds_id")
    def _compute_outstanding_account_id(self):
        super()._compute_outstanding_account_id()
        for payment in self.filtered("systore_funds_id"):
            payment.outstanding_account_id = payment.systore_funds_id


class AccountMove(models.Model):
    _inherit = "account.move"

    systore_collection_id = collection_field()
    systore_skip_collection = fields.Boolean(string="Omitir cobro automático", copy=False)
    systore_entry_id = fields.Many2one(
        "account.move", string="Asiento de cobro", readonly=True, copy=False,
        check_company=True, ondelete="restrict",
    )
    systore_customer_rule_id = fields.Many2one(
        "systore.collection", string="Cobro por cliente", compute="_compute_systore_customer_rule",
    )
    systore_payment_ids = fields.One2many(
        "account.payment", "systore_invoice_id", string="Cobro registrado", readonly=True, copy=False,
    )

    def _systore_customer_rule(self):
        if not self.partner_id or not self.company_id:
            return self.env["systore.collection"]
        return self.env["systore.collection"].search([
            ("company_id", "=", self.company_id.id), ("partner_id", "=", self.partner_id.id),
            ("active", "=", True),
        ], limit=1)

    @api.depends("partner_id", "company_id", "move_type", "state")
    def _compute_systore_customer_rule(self):
        for invoice in self:
            invoice.systore_customer_rule_id = (
                invoice._systore_customer_rule()
                if invoice.move_type == "out_invoice" and invoice.state == "draft" else False
            )

    def _post(self, soft=True):
        posted = super()._post(soft=soft)
        for invoice in posted.filtered(lambda m: m.move_type == "out_invoice" and m.state == "posted"):
            invoice.with_company(invoice.company_id)._systore_collect()
        return posted

    def _systore_collect(self):
        self.ensure_one()
        currency = self.currency_id
        if (self.systore_skip_collection or currency.compare_amounts(self.amount_residual, 0) <= 0
                or self.systore_payment_ids or self.systore_entry_id):
            return
        config = self.systore_collection_id or self._systore_customer_rule()
        if not config:
            return
        if self.matched_payment_ids.filtered(lambda p: not p.move_id and p.state in ("in_process", "paid")):
            raise UserError(_("Hay un pago vinculado sin asiento. Revíselo u omita el cobro automático."))
        if not config.active or config.company_id != self.company_id:
            raise UserError(_("La configuración de cobro está archivada o pertenece a otra compañía."))
        config._check_setup()
        journal, funds = config.journal_id, config.account_id
        if any(c and c != currency for c in (journal.currency_id, funds.currency_id)):
            raise UserError(_("La moneda del diario y de la cuenta debe ser compatible con la factura."))
        lines = self.line_ids.filtered(
            lambda line: line.account_id.account_type == "asset_receivable" and not line.reconciled
        )
        if len(lines.account_id) != 1 or len(lines.partner_id) != 1:
            raise UserError(_("El cobro requiere una única cuenta por cobrar y un único cliente."))
        self.systore_collection_id = config
        reference = " - ".join(filter(None, [self.invoice_origin, self.name]))
        if journal.type in ENTRY_JOURNALS:
            self._systore_collect_by_entry(lines, config, reference)
            return
        payment = self.env["account.payment"].create({
            "company_id": self.company_id.id,
            "payment_type": "inbound",
            "partner_type": "customer",
            "partner_id": lines.partner_id.id,
            "currency_id": currency.id,
            "amount": self.amount_residual,
            "date": self.date,
            "journal_id": journal.id,
            "payment_method_line_id": config._manual_method().id,
            "destination_account_id": lines.account_id.id,
            "systore_funds_id": funds.id,
            "systore_invoice_id": self.id,
            "memo": reference,
            "payment_reference": reference,
        })
        payment.action_post()
        entry = payment.move_id
        if entry.state != "posted" or entry.journal_id != journal or funds not in entry.line_ids.account_id:
            raise UserError(_("No se generó el asiento con la cuenta y el diario configurados."))
        counterpart = entry.line_ids.filtered(lambda line: line.account_id == lines.account_id)
        (lines | counterpart).reconcile()
        payment.action_validate()
        if not currency.is_zero(self.amount_residual) or self.payment_state != "paid":
            raise UserError(_("No se pudo liquidar la factura. Revise el diario y la cuenta de cobro."))

    def _systore_collect_by_entry(self, lines, config, reference):
        # Los diarios comerciales no disponen de métodos de account.payment.
        amount = self.amount_residual
        balance = self.currency_id._convert(amount, self.company_currency_id, self.company_id, self.date)
        common = {
            "name": reference, "partner_id": lines.partner_id.id,
            "currency_id": self.currency_id.id,
        }
        entry = self.with_context(default_move_type="entry").create({
            "move_type": "entry", "company_id": self.company_id.id,
            "journal_id": config.journal_id.id, "date": self.date,
            "currency_id": self.currency_id.id, "ref": reference,
            "line_ids": [
                Command.create(dict(common, account_id=config.account_id.id,
                                    debit=balance, amount_currency=amount)),
                Command.create(dict(common, account_id=lines.account_id.id,
                                    credit=balance, amount_currency=-amount, date_maturity=self.date)),
            ],
        })
        entry.action_post()
        if entry.state != "posted" or entry.journal_id != config.journal_id:
            raise UserError(_("No se pudo publicar el asiento en el diario configurado."))
        self.systore_entry_id = entry
        counterpart = entry.line_ids.filtered(lambda line: line.account_id == lines.account_id)
        (lines | counterpart).reconcile()
        if not self.currency_id.is_zero(self.amount_residual) or self.payment_state != "paid":
            raise UserError(_("No se pudo liquidar la factura con el asiento de cobro."))

    def _get_invoice_in_payment_state(self):
        # La confirmación de fondos de Systore liquida al cliente. El extracto
        # de la cuenta de tránsito se concilia de forma independiente.
        if self.move_type == "out_invoice" and self.currency_id.is_zero(self.amount_residual):
            payments = self._get_reconciled_payments()
            if payments and all(p.is_matched or p.systore_invoice_id == self for p in payments):
                return "paid"
        return super()._get_invoice_in_payment_state()
