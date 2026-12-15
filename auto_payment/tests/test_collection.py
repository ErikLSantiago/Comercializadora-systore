from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged("post_install", "-at_install")
class TestCollection(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.bank = cls.company_data["default_journal_bank"]
        cls.funds = cls.env["account.account"].create({
            "name": "Fondos en tránsito Systore",
            "code": "10998765",
            "account_type": "asset_current",
            "reconcile": True,
            "company_ids": [Command.set(cls.env.company.ids)],
        })
        cls.config = cls.env["systore.collection"].create({
            "name": "Cobro de prueba",
            "journal_id": cls.bank.id,
            "account_id": cls.funds.id,
        })

    def _invoice(self, **overrides):
        return self.env["account.move"].create({
            "move_type": "out_invoice",
            "partner_id": self.partner_a.id,
            "invoice_date": fields.Date.today(),
            "invoice_line_ids": [Command.create({
                "name": "Venta de prueba", "quantity": 1, "price_unit": 125,
                "account_id": self.company_data["default_account_revenue"].id,
                "tax_ids": [Command.clear()],
            })],
            **overrides,
        })

    def test_post_and_reconcile_once(self):
        invoice = self._invoice(systore_collection_id=self.config.id)
        invoice.action_post()
        invoice._systore_collect()
        payment = invoice.systore_payment_ids
        self.assertEqual(len(payment), 1)
        self.assertEqual(payment.journal_id, self.bank)
        self.assertEqual(payment.move_id.state, "posted")
        self.assertEqual(payment.amount, 125)
        self.assertEqual(len(payment.move_id.line_ids), 2)
        debit = payment.move_id.line_ids.filtered(lambda line: line.account_id == self.funds)
        self.assertEqual(debit.debit, 125)
        self.assertFalse(debit.reconciled)
        self.assertEqual(invoice.amount_residual, 0)
        self.assertEqual(invoice.payment_state, "paid")
        self.config.account_id = self.bank.default_account_id
        self.assertEqual(payment.outstanding_account_id, self.funds)

    def test_customer_rule_and_exclusions(self):
        self.config.partner_id = self.partner_a
        eligible = self._invoice()
        others = (self._invoice(systore_skip_collection=True)
                  | self._invoice(partner_id=self.partner_b.id)
                  | self._invoice(move_type="out_refund"))
        (eligible | others).action_post()
        self.assertEqual(eligible.payment_state, "paid")
        self.assertFalse(others.systore_payment_ids)

    def test_archived_rule_blocks_explicit_collection(self):
        invoice = self._invoice(systore_collection_id=self.config.id)
        self.config.active = False
        with self.assertRaises(UserError), self.env.cr.savepoint():
            invoice.action_post()
        self.assertEqual(invoice.state, "draft")

    def test_sale_propagation(self):
        order = self.env["sale.order"].create({
            "partner_id": self.partner_a.id,
            "systore_collection_id": self.config.id,
        })
        self.assertEqual(order._prepare_invoice()["systore_collection_id"], self.config.id)
        self.assertIn("systore_collection_id", order._get_invoice_grouping_keys())
