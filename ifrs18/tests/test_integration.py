# Copyright (c) 2026, ifrs18 contributors
# License: GNU General Public License v3. See license.txt

"""Integration tests. They need a site with ERPNext, and run in CI on v15 and v16."""

import json
from unittest.mock import patch

import frappe
from frappe.utils import flt, get_year_ending, get_year_start, nowdate

from ifrs18 import api
from ifrs18.compat import get_test_case
from ifrs18.engine.reports import BUILDERS, run
from ifrs18.install import sync_lines

COMPANY = "IFRS18 Test Company"
ABBR = "I18T"
PL = "IFRS 18 Statement of Profit or Loss"


def make_company(name, abbr, **values):
	if not frappe.db.exists("Company", name):
		frappe.get_doc(
			{
				"doctype": "Company",
				"company_name": name,
				"abbr": abbr,
				"default_currency": "SAR",
				"country": "Saudi Arabia",
				"create_chart_of_accounts_based_on": "Standard Template",
				"chart_of_accounts": "Standard",
				**values,
			}
		).insert()
	return name


def make_account(name, parent, account_type=""):
	full_name = f"{name} - {ABBR}"
	if not frappe.db.exists("Account", full_name):
		frappe.get_doc(
			{
				"doctype": "Account",
				"account_name": name,
				"parent_account": f"{parent} - {ABBR}",
				"company": COMPANY,
				"account_type": account_type,
			}
		).insert()
	return full_name


def journal(debit, credit, amount, voucher_type="Journal Entry"):
	cost_center = frappe.get_cached_value("Company", COMPANY, "cost_center")
	doc = frappe.get_doc(
		{
			"doctype": "Journal Entry",
			"voucher_type": voucher_type,
			"company": COMPANY,
			"posting_date": nowdate(),
			"accounts": [
				{"account": debit, "debit_in_account_currency": amount, "cost_center": cost_center},
				{"account": credit, "credit_in_account_currency": amount, "cost_center": cost_center},
			],
		}
	)
	doc.insert()
	doc.submit()
	return doc


class TestIFRS18(get_test_case()):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		make_company(COMPANY, ABBR)
		cls.bank = make_account("Test Bank", "Bank Accounts", "Bank")
		cls.capital = make_account("Test Capital", "Equity", "Equity")
		cls.plant = make_account("Test Plant", "Fixed Assets", "Fixed Asset")
		cls.loan = make_account("Test Bank Loan", "Loans (Liabilities)")
		cls.sales = f"Sales - {ABBR}"
		cls.salary = make_account("Test Salaries", "Indirect Expenses")
		cls.depreciation = make_account("Test Depreciation", "Indirect Expenses", "Depreciation")
		cls.interest = make_account("Test Loan Interest", "Indirect Expenses")
		cls.deposit = make_account("Test Interest on Deposits", "Indirect Income")
		for debit, credit, amount in (
			(cls.bank, cls.capital, 1000),
			(cls.bank, cls.loan, 500),
			(cls.plant, cls.bank, 400),
			(cls.bank, cls.sales, 900),
			(cls.salary, cls.bank, 200),
			(cls.interest, cls.bank, 25),
			(cls.bank, cls.deposit, 5),
		):
			journal(debit, credit, amount)
		journal(cls.depreciation, cls.plant, 40, "Depreciation Entry")
		# creating a company can commit, which would end the savepoint of a test
		cls.group = make_company("IFRS18 Test Group", "I18G", is_group=1)
		make_company("IFRS18 Test Child", "I18C", parent_company=cls.group)
		api.suggest_mappings(COMPANY)

	def setUp(self):
		super().setUp()
		# tests post entries, so each one starts from the same ledger
		frappe.db.savepoint("ifrs18_test")

	def tearDown(self):
		frappe.db.rollback(save_point="ifrs18_test")
		super().tearDown()

	def args(self, **values):
		today = nowdate()
		return {
			"company": COMPANY,
			"from_date": str(get_year_start(today)),
			"to_date": str(get_year_ending(today)),
			"comparatives": 0,
			**values,
		}

	def amounts(self, report, **values):
		result = run(report, self.args(**values))
		key = next(c["fieldname"] for c in result["columns"] if c["fieldtype"] == "Currency")
		return {r["code"]: flt(r.get(key), 2) for r in result["data"] if r["row_type"] != "account"}, result

	def test_profit_or_loss(self):
		amounts, _result = self.amounts(PL)
		self.assertEqual(amounts["OPERATING_PROFIT"], 660)
		self.assertEqual(amounts["PBFIT"], 665)
		self.assertEqual(amounts["PROFIT"], 640)

	def test_profit_agrees_with_erpnext(self):
		from erpnext.accounts.report.profit_and_loss_statement.profit_and_loss_statement import execute

		args = self.args()
		filters = frappe._dict(
			company=COMPANY,
			filter_based_on="Date Range",
			period_start_date=args["from_date"],
			period_end_date=args["to_date"],
			periodicity="Yearly",
			accumulated_values=1,
		)
		self.assertEqual(flt(execute(filters)[-1], 2), self.amounts(PL)[0]["PROFIT"])

	def test_position_and_cash_flow(self):
		position, _result = self.amounts("IFRS 18 Statement of Financial Position")
		self.assertEqual(position["TOTAL_ASSETS"], position["TOTAL_EQUITY_LIABILITIES"])
		cash, _result = self.amounts("IFRS 18 Statement of Cash Flows")
		self.assertEqual(cash["CLOSING_CASH"], 1780)
		self.assertEqual(cash["CFO"], 700)
		self.assertEqual(cash["CFI"], -395)
		self.assertEqual(cash["CFF"], 1475)

	def test_every_single_company_report_runs(self):
		for report in BUILDERS:
			if "Consolidated" not in report:
				frappe.get_attr(
					f"ifrs18.ifrs_18.report.{frappe.scrub(report)}.{frappe.scrub(report)}.execute"
				)(self.args(comparatives=1))

	def test_exchange_difference_query(self):
		exchange = make_account("Test Exchange Difference", "Indirect Expenses")
		journal(exchange, self.loan, 30)
		api.suggest_mappings(COMPANY)
		amounts, _result = self.amounts(PL)
		self.assertEqual(amounts["FIN_FX"], -30)

	def test_reclassification(self):
		doc = frappe.get_doc(
			{
				"doctype": "IFRS 18 Reclassification",
				"company": COMPANY,
				"title": "Lease interest",
				"posting_date": nowdate(),
				"reason": "Test",
				"items": [{"from_line": "OP_ADMIN", "to_line": "FIN_LEASE", "amount": -10}],
			}
		).insert()
		before = self.amounts(PL)[0]
		doc.submit()
		after = self.amounts(PL)[0]
		self.assertEqual(after["OPERATING_PROFIT"], before["OPERATING_PROFIT"] + 10)
		self.assertEqual(after["PROFIT"], before["PROFIT"])

	def test_approval_needs_reviewer_and_is_lost_on_change(self):
		name = frappe.db.get_value("IFRS 18 Account Mapping", {"account": self.salary})
		doc = frappe.get_doc("IFRS 18 Account Mapping", name)
		doc.status = "Approved"
		with patch("frappe.get_roles", return_value=["IFRS 18 Manager"]):
			self.assertRaises(frappe.PermissionError, doc.check_approver)
		doc.save()
		self.assertEqual(doc.approved_by, "Administrator")
		doc.function = "Cost of Sales"
		doc.save()
		self.assertEqual((doc.status, doc.approved_by), ("Suggested", None))

	def test_mapping_rejects_wrong_statement(self):
		name = frappe.db.get_value("IFRS 18 Account Mapping", {"account": self.salary})
		doc = frappe.get_doc("IFRS 18 Account Mapping", name)
		doc.line_item = "BS_CASH"
		self.assertRaises(frappe.ValidationError, doc.save)

	def test_snapshot_detects_ledger_change(self):
		snapshot = frappe.get_doc(
			{"doctype": "IFRS 18 Statement Snapshot", "report": PL, **self.args()}
		).insert()
		self.assertRaises(frappe.ValidationError, snapshot.submit)  # mappings are not approved yet
		snapshot.reload()
		names = frappe.get_all(
			"IFRS 18 Account Mapping", filters={"company": COMPANY, "status": "Suggested"}, pluck="name"
		)
		api.approve_mappings(json.dumps(names))
		snapshot.submit()
		self.assertEqual(snapshot.check_ledger(), "Matches Ledger")
		journal(self.salary, self.bank, 1)
		self.assertEqual(snapshot.check_ledger(), "Ledger Changed")

	def test_export_pack(self):
		args = self.args()
		api.export_pack(args["company"], args["from_date"], args["to_date"], 1)
		self.assertTrue(frappe.response["filecontent"].startswith(b"PK"))

	def test_number_cards(self):
		with patch("frappe.defaults.get_user_default", return_value=COMPANY):
			self.assertEqual(api.card_operating_profit()["fieldtype"], "Currency")
			self.assertGreaterEqual(api.card_mapping_coverage()["value"], 0)
			self.assertGreaterEqual(api.card_accounts_to_review()["value"], 0)

	def test_group(self):
		entry = {
			"doctype": "IFRS 18 Elimination",
			"company": self.group,
			"title": "Test",
			"posting_date": nowdate(),
			"reason": "Test",
			"items": [{"line_item": "OP_REV", "debit": 50}, {"line_item": "OP_COS", "credit": 40}],
		}
		self.assertRaises(frappe.ValidationError, frappe.get_doc(entry).insert)
		entry["items"].append({"line_item": "BS_INV", "credit": 10})
		frappe.get_doc(entry).insert().submit()
		args = self.args(company=self.group)
		rows = {r["code"]: r for r in run("IFRS 18 Consolidated Profit or Loss", args)["data"]}
		self.assertEqual(rows["PROFIT"]["group_total"], -10)
		rows = {r["code"]: r for r in run("IFRS 18 Consolidated Financial Position", args)["data"]}
		self.assertEqual(rows["TOTAL_ASSETS"]["group_total"], rows["TOTAL_EQUITY_LIABILITIES"]["group_total"])

	def test_seed_keeps_user_labels(self):
		frappe.db.set_value("IFRS 18 Line Item", "OP_ADMIN", "label", "Overheads")
		sync_lines()
		self.assertEqual(frappe.db.get_value("IFRS 18 Line Item", "OP_ADMIN", "label"), "Overheads")
