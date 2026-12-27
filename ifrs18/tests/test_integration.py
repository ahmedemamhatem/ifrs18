# Copyright (c) 2026, ifrs18 contributors
# License: GNU General Public License v3. See license.txt

"""Integration tests. They need a site with ERPNext, and run in CI on v15 and v16."""

import json
from unittest.mock import patch

import frappe
from frappe.utils import flt, get_year_ending, get_year_start, nowdate

from ifrs18 import api
from ifrs18.approval import is_restricted
from ifrs18.compat import get_test_case
from ifrs18.engine.reports import BUILDERS, run
from ifrs18.ifrs_18.doctype.ifrs_18_statement_snapshot.ifrs_18_statement_snapshot import get_hash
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
		cls.child = make_company("IFRS18 Test Child", "I18C", parent_company=cls.group)
		for letter in ("A", "B"):
			make_company(f"IFRS18 Test Group {letter}", f"I18{letter}", parent_company=cls.group)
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
			if "Consolidated" not in report and "Intercompany" not in report:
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
		# a browser can send any fingerprint, so only the stored one counts
		snapshot.content_hash = get_hash(snapshot.build_content())
		self.assertEqual(snapshot.check_ledger(), "Ledger Changed")
		self.assertEqual(
			frappe.db.get_value("IFRS 18 Statement Snapshot", snapshot.name, "status"), "Ledger Changed"
		)

	def approve_all(self):
		names = frappe.get_all(
			"IFRS 18 Account Mapping", filters={"company": COMPANY, "status": "Suggested"}, pluck="name"
		)
		api.approve_mappings(names)

	def make_user(self, email, *roles):
		if not frappe.db.exists("User", email):
			user = frappe.get_doc(
				{"doctype": "User", "email": email, "first_name": "Test", "send_welcome_email": 0}
			).insert()
			user.add_roles(*roles)
		return email

	def test_limited_user_cannot_see_whole_company_figures(self):
		self.approve_all()
		snapshot = frappe.get_doc(
			{"doctype": "IFRS 18 Statement Snapshot", "report": PL, **self.args()}
		).insert()
		snapshot.submit()
		email = self.make_user("ifrs18-limited@example.com", "IFRS 18 Reviewer", "Accounts Manager")
		permission = {"doctype": "User Permission", "user": email}
		frappe.get_doc({**permission, "allow": "Company", "for_value": COMPANY}).insert()
		names = lambda: frappe.get_list("IFRS 18 Statement Snapshot", pluck="name")
		try:
			frappe.set_user(email)
			self.assertFalse(is_restricted())
			self.assertIn(snapshot.name, names())
			self.assertTrue(frappe.has_permission(snapshot.doctype, "read", snapshot))
			self.assertEqual(snapshot.check_ledger(), "Matches Ledger")

			frappe.set_user("Administrator")
			cost_center = frappe.get_cached_value("Company", COMPANY, "cost_center")
			frappe.get_doc({**permission, "allow": "Cost Center", "for_value": cost_center}).insert()
			frappe.set_user(email)
			self.assertTrue(is_restricted())
			self.assertEqual(names(), [])
			self.assertFalse(frappe.has_permission(snapshot.doctype, "read", snapshot))
			self.assertRaises(frappe.PermissionError, snapshot.check_ledger)
			self.assertIn("only part of the ledger", run(PL, self.args())["message"])
		finally:
			frappe.set_user("Administrator")

	def test_cards_do_not_fail_without_report_access(self):
		email = self.make_user("ifrs18-no-ledger@example.com", "System Manager")
		try:
			frappe.set_user(email)
			for card in (
				api.card_operating_profit,
				api.card_mapping_coverage,
				api.card_accounts_to_review,
			):
				self.assertIsNone(card()["value"])
		finally:
			frappe.set_user("Administrator")

	def test_second_person_approves(self):
		profile = frappe.get_doc(
			{"doctype": "IFRS 18 Company Profile", "company": COMPANY, "separate_approver": 1}
		).insert()
		mapping = frappe.get_doc("IFRS 18 Account Mapping", {"account": self.salary})
		self.assertEqual(mapping.prepared_by, "Administrator")
		mapping.status = "Approved"
		self.assertRaises(frappe.PermissionError, mapping.save)
		entry = frappe.get_doc(
			{
				"doctype": "IFRS 18 Reclassification",
				"company": COMPANY,
				"title": "Test",
				"posting_date": nowdate(),
				"reason": "Test",
				"items": [{"from_line": "OP_ADMIN", "to_line": "FIN_LEASE", "amount": -10}],
			}
		).insert()
		self.assertRaises(frappe.PermissionError, entry.submit)

		email = self.make_user("ifrs18-reviewer@example.com", "IFRS 18 Reviewer", "Accounts Manager")
		try:
			frappe.set_user(email)
			mapping.reload()
			mapping.status, mapping.prepared_by = "Approved", "forged@example.com"
			mapping.save()
			self.assertEqual((mapping.approved_by, mapping.prepared_by), (email, "Administrator"))
			frappe.get_doc("IFRS 18 Reclassification", entry.name).submit()
			# the reviewer can edit the profile, but cannot switch the rule off
			profile.reload()
			profile.separate_approver = 0
			self.assertRaises(frappe.PermissionError, profile.save)
		finally:
			frappe.set_user("Administrator")

	def test_setting_changed_after_approval_needs_judgement(self):
		profile = frappe.get_doc({"doctype": "IFRS 18 Company Profile", "company": COMPANY}).insert()
		self.approve_all()
		self.assertEqual(self.compliance()["approved"], "Pass")
		profile.reload()
		profile.tax_rate = 15
		profile.save()
		self.assertEqual(self.compliance()["approved"], "Needs Your Judgement")

	def test_export_removes_control_characters(self):
		self.assertEqual(api.excel_text("Bank\x02 A"), "Bank A")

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
		# balance sheet lines need a period
		self.assertRaises(frappe.ValidationError, frappe.get_doc(entry).insert)
		args = self.args(company=self.group)
		entry.update({"from_date": args["from_date"], "posting_date": args["to_date"]})
		frappe.get_doc(entry).insert().submit()
		partial = run("IFRS 18 Consolidated Profit or Loss", {**args, "to_date": nowdate()})
		if nowdate() != args["to_date"]:
			self.assertIn("another reporting period", partial["message"])
		rows = {r["code"]: r for r in run("IFRS 18 Consolidated Profit or Loss", args)["data"]}
		self.assertEqual(rows["PROFIT"]["group_total"], -10)
		rows = {r["code"]: r for r in run("IFRS 18 Consolidated Financial Position", args)["data"]}
		self.assertEqual(rows["TOTAL_ASSETS"]["group_total"], rows["TOTAL_EQUITY_LIABILITIES"]["group_total"])

	def test_intercompany_journals_become_a_draft_elimination(self):
		companies = [f"IFRS18 Test Group {x}" for x in ("A", "B")]
		income = self.inter_company_journal(companies[0], "Earnest Money - I18A", "Sales - I18A")
		cost = self.inter_company_journal(
			companies[1], "Administrative Expenses - I18B", "Unsecured Loans - I18B", income.name
		)
		# ERPNext links the first journal back to the second
		self.assertEqual(
			frappe.db.get_value("Journal Entry", income.name, "inter_company_journal_entry_reference"),
			cost.name,
		)
		for company in companies:
			api.suggest_mappings(company)

		args = self.args(company=self.group)
		data = run("IFRS 18 Intercompany Matching", args)["data"]
		self.assertEqual([(d["difference"], d["eliminated"]) for d in data], [(0, 100), (0, 100)])
		draft = lambda: api.draft_eliminations(args["company"], args["from_date"], args["to_date"])
		result = draft()
		self.assertEqual((len(result["created"]), result["unmatched"]), (2, 0))
		self.assertEqual(draft()["created"], result["created"])  # replaced, not repeated
		before = self.group_total("PROFIT")
		for name in result["created"]:
			doc = frappe.get_doc("IFRS 18 Elimination", name)
			self.assertEqual((doc.docstatus, doc.total_debit, doc.total_credit), (0, 100, 100))
			doc.submit()
		self.assertEqual(self.group_total("PROFIT"), before)
		self.assertFalse(self.group_total("OP_REV"))
		kept = draft()
		self.assertEqual((kept["created"], len(kept["kept"])), ([], 2))

	def test_invoice_and_party_queries(self):
		from ifrs18.engine import group_gl
		from ifrs18.engine.review import get_pairs

		internal = {("Customer", "X"): "IFRS18 Test Group B"}
		with patch.object(group_gl, "get_internal_parties", return_value=internal):
			self.assertEqual(get_pairs(frappe._dict(self.args(company=self.group)))[0], [])

	def inter_company_journal(self, company, debit, credit, reference=None):
		amount = 100
		cost_center = frappe.get_cached_value("Company", company, "cost_center")
		doc = frappe.get_doc(
			{
				"doctype": "Journal Entry",
				"voucher_type": "Inter Company Journal Entry",
				"company": company,
				"posting_date": nowdate(),
				"inter_company_journal_entry_reference": reference,
				"accounts": [
					{"account": debit, "debit_in_account_currency": amount, "cost_center": cost_center},
					{"account": credit, "credit_in_account_currency": amount, "cost_center": cost_center},
				],
			}
		).insert()
		doc.submit()
		return doc

	def group_total(self, code):
		rows = run("IFRS 18 Consolidated Profit or Loss", self.args(company=self.group))["data"]
		return next((r["group_total"] for r in rows if r["code"] == code), 0)

	def test_suggestions_learn_from_another_company(self):
		mapping = frappe.get_doc("IFRS 18 Account Mapping", {"account": f"Marketing Expenses - {ABBR}"})
		self.assertEqual(mapping.line_item, "OP_SELL")
		mapping.update({"line_item": "OP_RND", "function": "Research and Development"})
		mapping.save()
		api.approve_mappings([mapping.name])
		api.suggest_mappings(self.child)
		learned = frappe.get_doc("IFRS 18 Account Mapping", {"account": "Marketing Expenses - I18C"})
		self.assertEqual((learned.line_item, learned.status), ("OP_RND", "Suggested"))
		self.assertIn("approved before", learned.reason)

	def answers(self, **values):
		return {
			"invests_in_financial_assets": "No",
			"invests_in_property": "No",
			"provides_financing": "No",
			"cost_view": "By type of cost",
			"can_trace_fx": "Yes",
			"zakat": "With income tax",
			"publishes_measures": "No",
			**values,
		}

	def test_guided_setup(self):
		questions = api.get_setup_questions(COMPANY)["questions"]
		self.assertEqual(
			{q["code"] for q in questions} - set(self.answers()),
			{"cash_relates_to_financing", "keep_subtotal"},
		)
		preview = api.preview_setup(COMPANY, json.dumps(self.answers()))
		self.assertEqual(len(preview), len(self.answers()))
		self.assertFalse(frappe.db.exists("IFRS 18 Company Profile", COMPANY))
		api.apply_setup(COMPANY, json.dumps(self.answers()), "A trading company", None, 15)
		profile = frappe.get_doc("IFRS 18 Company Profile", COMPANY)
		self.assertEqual((profile.expense_presentation, profile.tax_rate), ("By Nature", 15))
		self.assertEqual((len(profile.answers), profile.assessed_by), (7, "Administrator"))
		self.assertRaises(frappe.ValidationError, api.apply_setup, COMPANY, {"zakat": "No zakat"})
		with patch("frappe.has_permission", side_effect=frappe.PermissionError):
			self.assertRaises(frappe.PermissionError, api.apply_setup, COMPANY, self.answers())

	def compliance(self):
		return {r["code"]: r["level"] for r in run("IFRS 18 Compliance Check", self.args())["data"]}

	def test_accounts_without_mapping_are_not_approved(self):
		frappe.db.delete("IFRS 18 Account Mapping", {"company": COMPANY})
		self.assertEqual(self.compliance()["approved"], "Fail")

	def test_compliance_check_follows_the_work(self):
		before = self.compliance()
		self.assertEqual((before["activities"], before["notes"]), ("Fail", "Fail"))
		self.assertEqual((before["position"], before["cash_flow"], before["subtotals"]), ("Pass",) * 3)
		args = self.args()
		api.apply_setup(COMPANY, self.answers(), "A trading company", args["from_date"])
		names = frappe.get_all("IFRS 18 Account Mapping", filters={"company": COMPANY}, pluck="name")
		api.approve_mappings(names)
		result = api.draft_notes(COMPANY, args["from_date"], args["to_date"])
		self.assertEqual(len(result["created"]), 2)  # basis of presentation and transition
		self.assertEqual(api.draft_notes(COMPANY, args["from_date"], args["to_date"])["created"], [])
		middle = self.compliance()
		self.assertEqual((middle["activities"], middle["approved"]), ("Pass", "Pass"))
		self.assertEqual((middle["notes"], middle["measures"]), ("Needs Your Judgement", "Pass"))
		for name in result["created"]:
			frappe.get_doc("IFRS 18 Note", name).submit()
		self.assertEqual(self.compliance()["notes"], "Pass")

	def test_note_with_open_parts_cannot_be_submitted(self):
		args = self.args()
		api.draft_notes(COMPANY, args["from_date"], args["to_date"])
		note = frappe.get_doc(
			"IFRS 18 Note", {"company": COMPANY, "note_type": "Operating Expenses by Nature", "docstatus": 0}
		)
		self.assertIn("<table", note.text_en)
		self.assertIn("40.00", note.text_ar)
		self.assertRaises(frappe.ValidationError, note.submit)
		note.reload()
		note.text_en = "Changed"
		note.save()
		note.rewrite()
		self.assertIn("40.00", note.text_en)

	def test_unusual_movements(self):
		names = frappe.get_all("IFRS 18 Account Mapping", filters={"company": COMPANY}, pluck="name")
		api.approve_mappings(names)
		rows = run("IFRS 18 Unusual Movements", self.args())["data"]
		found = {r["account"]: r for r in rows}
		self.assertEqual((found[self.sales]["change"], found[self.sales]["percent"]), (900, None))
		self.assertTrue(all(r["level"] in ("High", "Medium") for r in rows))

	def test_seed_keeps_user_labels(self):
		frappe.db.set_value("IFRS 18 Line Item", "OP_ADMIN", "label", "Overheads")
		sync_lines()
		self.assertEqual(frappe.db.get_value("IFRS 18 Line Item", "OP_ADMIN", "label"), "Overheads")
