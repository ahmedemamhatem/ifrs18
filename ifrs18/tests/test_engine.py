# Copyright (c) 2026, ifrs18 contributors
# License: GNU General Public License v3. See license.txt

"""Tests of the calculation core. They need no site: python -m unittest ifrs18.tests.test_engine"""

import datetime
import random
import unittest
from datetime import date

from ifrs18.engine import cashflow, consolidate, core, position
from ifrs18.engine.suggest import suggest

CATALOG = core.build_catalog(core.load_standard_lines())
K = "p1"

# account: (root type, mapping)
CHART = {
	"Cash": ("Asset", {"line_item": "BS_CASH"}),
	"Receivable": ("Asset", {"line_item": "BS_TR"}),
	"Inventory": ("Asset", {"line_item": "BS_INV"}),
	"Plant": ("Asset", {"line_item": "BS_PPE"}),
	"Bond": ("Asset", {"line_item": "BS_FA_NC"}),
	"ROU": ("Asset", {"line_item": "BS_ROU"}),
	"Payable": ("Liability", {"line_item": "BS_TP"}),
	"Loan": ("Liability", {"line_item": "BS_BORR_NC"}),
	"Lease": ("Liability", {"line_item": "BS_LEASE_NC"}),
	"Tax Payable": ("Liability", {"line_item": "BS_CTL"}),
	"Mystery Liability": ("Liability", {}),
	"Capital": ("Equity", {"line_item": "EQ_CAP"}),
	"Retained": ("Equity", {"line_item": "EQ_RE"}),
	"Revaluation": ("Equity", {"line_item": "EQ_OCI", "oci_line": "OCI_REVAL"}),
	"Sales": ("Income", {"line_item": "OP_REV"}),
	"Cash Interest": ("Income", {"line_item": "INV_CASH"}),
	"Bond Interest": ("Income", {"line_item": "INV_INT"}),
	"Disposal Gain": ("Income", {"line_item": "OP_DISP"}),
	"COGS": ("Expense", {"line_item": "OP_COS", "nature": "Raw Materials and Consumables"}),
	"Salaries": (
		"Expense",
		{"line_item": "OP_EMP", "nature": "Employee Benefits", "function": "Administrative"},
	),
	"Depreciation": (
		"Expense",
		{"line_item": "OP_DEP", "nature": "Depreciation", "function": "Administrative"},
	),
	"Loan Interest": ("Expense", {"line_item": "FIN_BORR"}),
	"Lease Interest": ("Expense", {"line_item": "FIN_LEASE"}),
	"Exchange": ("Expense", {"line_item": "OP_FX"}),
	"Tax": ("Expense", {"line_item": "TAX_INC"}),
	"Zakat": ("Expense", {"line_item": "TAX_ZAKAT"}),
	"Mystery Expense": ("Expense", {}),
}
ACCOUNTS = {
	name: {"root_type": root, "parent_account": None, "is_group": 0} for name, (root, _m) in CHART.items()
}
MAPPINGS = core.resolve_mappings(ACCOUNTS, {name: m for name, (_r, m) in CHART.items() if m})


def rows_from(journals, key=K):
	"""journals: (debit account, credit account, amount)"""
	totals = {}
	for debit, credit, amount in journals:
		totals[debit] = totals.get(debit, 0) + amount
		totals[credit] = totals.get(credit, 0) - amount
	return [{"account": a, "cost_center": None, "key": key, "amount": v} for a, v in totals.items()]


def split_rows(rows):
	pl = [r for r in rows if ACCOUNTS[r["account"]]["root_type"] in ("Income", "Expense")]
	return pl, [r for r in rows if r not in pl]


MANUFACTURER = [
	("Cash", "Capital", 1000),
	("Plant", "Cash", 400),
	("Cash", "Loan", 300),
	("Inventory", "Payable", 500),
	("COGS", "Inventory", 350),
	("Receivable", "Sales", 900),
	("Cash", "Receivable", 700),
	("Payable", "Cash", 420),
	("Salaries", "Cash", 150),
	("Depreciation", "Plant", 40),
	("Loan Interest", "Cash", 18),
	("Cash", "Cash Interest", 6),
	("Tax", "Tax Payable", 60),
	("Tax Payable", "Cash", 25),
	("Cash", "Plant", 30),
	("Cash", "Disposal Gain", 5),
	("Retained", "Cash", 50),
]


def cash_flow(rows, profile, journals_opening=0.0):
	pl, balance = split_rows(rows)
	facts = core.build_facts(pl, MAPPINGS, profile, CATALOG)
	records, cash_accounts = cashflow.cash_flow_records(facts, balance, ACCOUNTS, MAPPINGS, profile, CATALOG)
	closing = journals_opening + sum(r["amount"] for r in balance if r["account"] in cash_accounts)
	return cashflow.statement_of_cash_flows(records, {K: journals_opening}, {K: closing}, [K], CATALOG)


class TestProfitOrLoss(unittest.TestCase):
	def statement(self, rows, profile=None, **options):
		profile = core.make_profile(profile)
		facts = core.build_facts(split_rows(rows)[0], MAPPINGS, profile, CATALOG)
		rows, totals = core.statement_of_profit_or_loss(facts, [K], profile, CATALOG, **options)
		return facts, rows, {code: round(v[K], 2) for code, v in totals.items()}

	def test_manufacturer_subtotals(self):
		_facts, rows, totals = self.statement(rows_from(MANUFACTURER))
		self.assertEqual(totals["GROSS_PROFIT"], 550)
		self.assertEqual(totals["OPERATING_PROFIT"], 365)  # 900 - 350 - 150 - 40 + 5
		self.assertEqual(totals["OPDAI"], 405)
		self.assertEqual(totals["PBFIT"], 371)
		self.assertEqual(totals["PBT"], 353)
		self.assertEqual(totals["PROFIT"], 293)
		codes = [r["code"] for r in rows if r["row_type"] == "subtotal"]
		self.assertEqual(codes, ["GROSS_PROFIT", "OPERATING_PROFIT", "PBFIT", "PBT", "PROFIT"])

	def test_layout_never_changes_profit(self):
		results = set()
		for layout in (core.BY_NATURE, core.BY_FUNCTION, core.MIXED):
			facts, _rows, totals = self.statement(rows_from(MANUFACTURER), {"expense_presentation": layout})
			results.add((totals["OPERATING_PROFIT"], totals["PROFIT"]))
			lines = {f["line"] for f in facts if f["account"] == "Salaries"}
			self.assertEqual(lines, {"OP_ADMIN"} if layout == core.BY_FUNCTION else {"OP_EMP"})
		self.assertEqual(len(results), 1)

	def test_lender_moves_borrowing_costs_but_not_lease_interest(self):
		journals = [
			("Loan Interest", "Cash", 100),
			("Lease Interest", "Cash", 10),
			("Cash", "Cash Interest", 7),
		]
		facts, rows, _totals = self.statement(rows_from(journals), {"provides_financing": 1})
		category = {f["account"]: f["category"] for f in facts}
		self.assertEqual(category["Loan Interest"], core.OPERATING)
		self.assertEqual(category["Lease Interest"], core.FINANCING)
		self.assertEqual(category["Cash Interest"], core.INVESTING)
		self.assertIn("PBFIT", [r["code"] for r in rows])

	def test_operating_policy_prohibits_subtotal_and_moves_cash_income(self):
		profile = {"provides_financing": 1, "unrelated_financing_policy": core.OPERATING}
		journals = [
			("Loan Interest", "Cash", 100),
			("Cash", "Cash Interest", 7),
			("Cash", "Bond Interest", 3),
		]
		facts, rows, _totals = self.statement(rows_from(journals), profile)
		category = {f["account"]: f["category"] for f in facts}
		self.assertEqual(category["Cash Interest"], core.OPERATING)
		self.assertEqual(category["Bond Interest"], core.INVESTING)
		codes = [r["code"] for r in rows]
		self.assertNotIn("PBFIT", codes)
		self.assertIn("OP_AND_INV", codes)

	def test_unrelated_borrowing_of_lender_follows_policy(self):
		for policy, expected in ((core.FINANCING, "FIN_BORR"), (core.OPERATING, "OP_INT_EXP")):
			profile = core.make_profile({"provides_financing": 1, "unrelated_financing_policy": policy})
			self.assertEqual(core.resolve_line("FIN_BORR", profile, CATALOG, "No"), expected)
			self.assertEqual(
				core.resolve_line("FIN_BORR", profile, CATALOG, "Cannot Distinguish"), "OP_INT_EXP"
			)

	def test_investor(self):
		profile = core.make_profile({"invests_in_financial_assets": 1})
		self.assertEqual(core.resolve_line("INV_INT", profile, CATALOG), "OP_INVEST_INC")
		self.assertEqual(core.resolve_line("INV_CASH", profile, CATALOG), "OP_INVEST_INC")
		self.assertEqual(core.resolve_line("INV_PROP", profile, CATALOG), "INV_PROP")
		self.assertEqual(core.resolve_line("INV_ASSOC", profile, CATALOG), "INV_ASSOC")
		self.assertEqual(core.resolve_line("FIN_BORR", profile, CATALOG), "FIN_BORR")

	def test_zakat_policy(self):
		rows = rows_from([("Zakat", "Tax Payable", 20)])
		self.assertEqual(self.statement(rows)[2]["OPERATING_PROFIT"], 0)
		self.assertEqual(
			self.statement(rows, {"zakat_treatment": core.OPERATING})[2]["OPERATING_PROFIT"], -20
		)

	def test_unmapped_is_operating_and_visible(self):
		facts, rows, totals = self.statement(rows_from([("Mystery Expense", "Cash", 9)]))
		self.assertEqual(facts[0]["line"], "OP_UNMAPPED")
		self.assertEqual(totals["OPERATING_PROFIT"], -9)
		self.assertIn("OP_UNMAPPED", [r["code"] for r in rows])

	def test_parent_mapping_is_inherited(self):
		accounts = {
			"Expenses": {"is_group": 1, "parent_account": None},
			"Admin": {"is_group": 1, "parent_account": "Expenses"},
			"Rent": {"is_group": 0, "parent_account": "Admin"},
			"Fuel": {"is_group": 0, "parent_account": "Admin"},
		}
		resolved = core.resolve_mappings(
			accounts, {"Expenses": {"line_item": "OP_OTH_EXP"}, "Fuel": {"line_item": "OP_COS"}}
		)
		self.assertEqual(resolved["Rent"]["source"], "Expenses")
		self.assertTrue(resolved["Rent"]["inherited"])
		self.assertEqual(resolved["Fuel"]["line_item"], "OP_COS")

	def test_function_split(self):
		rules = [
			{
				"account": "Salaries",
				"cost_center": "Factory",
				"allocations": [{"function": "Cost of Sales", "percentage": 100}],
			},
			{
				"account": "Salaries",
				"cost_center": None,
				"allocations": [
					{"function": "Selling and Distribution", "percentage": 33.33},
					{"function": "Administrative", "percentage": 66.67},
				],
			},
		]
		rows = [
			{"account": "Salaries", "cost_center": "Line 1", "key": K, "amount": 100},
			{"account": "Salaries", "cost_center": "Office", "key": K, "amount": 10.01},
		]
		facts = core.build_facts(
			rows, MAPPINGS, core.make_profile(), CATALOG, rules, {"Line 1": "Factory", "Factory": "Main"}
		)
		by_line = core.pivot(facts, "line", [K])
		self.assertEqual(by_line["OP_COS"][K], -100)
		self.assertAlmostEqual(by_line["OP_SELL"][K] + by_line["OP_ADMIN"][K], -10.01, places=10)

	def test_nature_matrix(self):
		facts, _rows, _totals = self.statement(rows_from(MANUFACTURER))
		columns, matrix = core.nature_matrix(facts, [K], CATALOG)
		totals = {r["nature"]: r["total"] for r in matrix}
		self.assertEqual(columns, ["OP_ADMIN"])
		self.assertEqual((totals["Depreciation"], totals["Employee Benefits"]), (40, 150))

	def test_transition_nets_to_zero(self):
		facts, _rows, totals = self.statement(rows_from(MANUFACTURER))
		by_caption, by_line = core.transition_reconciliation(facts, [K], CATALOG)
		self.assertAlmostEqual(sum(c["total"][K] for c in by_caption), totals["PROFIT"])
		self.assertAlmostEqual(sum(c["total"][K] for c in by_line), totals["PROFIT"])

	def test_reclassification_keeps_profit(self):
		profile = core.make_profile()
		entry = {"key": K, "from_line": "OP_ADMIN", "to_line": "FIN_LEASE", "amount": -30, "reference": "R1"}
		facts = core.reclassification_facts([entry], profile, CATALOG)
		totals = core.compute_subtotals(facts, [K])
		self.assertEqual(totals["OPERATING_PROFIT"][K], 30)
		self.assertEqual(totals["PROFIT"][K], 0)


class TestForeignExchange(unittest.TestCase):
	LINES = {"Loan": "FIN_FX", "Payable": "OP_FX", "Cash": "INV_FX_CASH", "Receivable": "OP_FX"}

	def attribute(self, entries, **kwargs):
		entries = [{"account": a, "amount": v} for a, v in entries]
		return core.attribute_fx(entries, {"Exchange"}, self.LINES, **kwargs)

	def test_payment_follows_settled_item(self):
		self.assertEqual(
			self.attribute([("Payable", 100), ("Cash", -103), ("Exchange", 3)]), ({"OP_FX": 1.0}, False)
		)
		self.assertEqual(
			self.attribute([("Loan", 100), ("Cash", -103), ("Exchange", 3)]), ({"FIN_FX": 1.0}, False)
		)

	def test_cash_only_and_mixed(self):
		self.assertEqual(self.attribute([("Cash", 5), ("Exchange", -5)]), ({"INV_FX_CASH": 1.0}, False))
		shares, ambiguous = self.attribute([("Loan", 50), ("Payable", 50), ("Cash", -90), ("Exchange", -10)])
		self.assertEqual((shares, ambiguous), ({"OP_FX": 1.0}, True))

	def test_revaluation_is_exact(self):
		shares, ambiguous = self.attribute(
			[("Loan", -30), ("Payable", -10), ("Exchange", 40)], is_revaluation=True
		)
		self.assertEqual(shares, {"FIN_FX": 0.75, "OP_FX": 0.25})
		self.assertFalse(ambiguous)

	def test_unknown_account_is_ambiguous(self):
		self.assertTrue(self.attribute([("Odd", 1), ("Exchange", -1)])[1])
		self.assertTrue(self.attribute([("Odd", 1), ("Exchange", -1)], is_revaluation=True)[1])


class TestPositionAndCashFlow(unittest.TestCase):
	def test_position_balances(self):
		records = position.balance_records(rows_from(MANUFACTURER), ACCOUNTS, MAPPINGS, CATALOG)
		_rows, totals = position.statement_of_financial_position(records, [K], CATALOG)
		self.assertAlmostEqual(totals["DIFFERENCE"][K], 0)
		self.assertEqual(totals["Equity"][K], 1000 - 50 + 293)

	def test_position_reclassification_balances(self):
		entries = [{"key": K, "from_line": "BS_BORR_NC", "to_line": "BS_BORR_C", "amount": 100}]
		entries.append({"key": K, "from_line": "BS_CASH", "to_line": "BS_BORR_C", "amount": -40})
		records = position.reclassification_records(entries, CATALOG)
		_rows, totals = position.statement_of_financial_position(records, [K], CATALOG)
		self.assertAlmostEqual(totals["DIFFERENCE"][K], 0)
		self.assertEqual(totals["TOTAL_ASSETS"][K], 40)

	def test_cash_flow_of_manufacturer(self):
		rows, totals = cash_flow(rows_from(MANUFACTURER), core.make_profile())
		values = {r["code"]: r["values"][K] for r in rows if r["row_type"] == "line"}
		self.assertEqual(values["OPERATING_PROFIT"], 365)
		self.assertEqual(values["CF_ADJ_DA"], 40)
		self.assertEqual(values["CF_ADJ_DISP"], -5)
		self.assertEqual(values["CF_INV_PPE"], -365)  # 400 bought, 35 received on disposal
		self.assertEqual(values["CF_INV_INTR"], 6)
		self.assertEqual(values["CF_FIN_INTP"], -18)
		self.assertEqual(values["CF_TAX"], -25)
		self.assertEqual(values["CF_FIN_DIVP"], -50)
		self.assertEqual(totals["CFO"][K], 105)  # 700 - 420 - 150 - 25
		self.assertAlmostEqual(totals["DIFFERENCE"][K], 0)

	def test_lender_interest_paid_is_operating(self):
		profile = core.make_profile({"provides_financing": 1})
		rows, totals = cash_flow(rows_from([("Loan Interest", "Cash", 18)]), profile)
		self.assertEqual(totals["CFO"][K], -18)
		self.assertNotIn("CF_FIN_INTP", [r["code"] for r in rows])

	def test_random_ledgers_always_reconcile(self):
		"""Any balanced ledger, under any profile, must balance and explain the movement in cash."""
		rng = random.Random(18)
		names = list(CHART)
		for _ in range(300):
			journals = [
				(*rng.sample(names, 2), rng.randint(1, 10**6) / 100) for _ in range(rng.randint(1, 60))
			]
			rows = rows_from(journals)
			profile = core.make_profile(
				{
					"invests_in_financial_assets": rng.randint(0, 1),
					"provides_financing": rng.randint(0, 1),
					"cash_relates_to_financing": rng.randint(0, 1),
					"unrelated_financing_policy": rng.choice([core.OPERATING, core.FINANCING]),
					"expense_presentation": rng.choice([core.BY_NATURE, core.BY_FUNCTION, core.MIXED]),
					"zakat_treatment": rng.choice([core.OPERATING, core.INCOME_TAXES]),
					"interest_paid_category": rng.choice(
						["Automatic", core.OPERATING, core.INVESTING, core.FINANCING]
					),
					"interest_received_category": rng.choice(
						["Automatic", core.OPERATING, core.INVESTING, core.FINANCING]
					),
				}
			)
			_rows, totals = cash_flow(rows, profile, 12.34)
			self.assertAlmostEqual(totals["DIFFERENCE"][K], 0, places=4)

			records = position.balance_records(rows, ACCOUNTS, MAPPINGS, CATALOG)
			_rows, bs = position.statement_of_financial_position(records, [K], CATALOG)
			self.assertAlmostEqual(bs["DIFFERENCE"][K], 0, places=4)

			pl, _balance = split_rows(rows)
			facts = core.build_facts(pl, MAPPINGS, profile, CATALOG)
			profit = core.compute_subtotals(facts, [K])["PROFIT"][K]
			self.assertAlmostEqual(profit, -sum(r["amount"] for r in pl), places=4)

	def test_changes_in_equity(self):
		journals = [*MANUFACTURER, ("Plant", "Revaluation", 80)]
		rows = rows_from(journals)
		closing = position.balance_records(rows, ACCOUNTS, MAPPINGS, CATALOG)
		movements = split_rows(rows)[1]
		_components, table = position.statement_of_changes_in_equity(
			closing, movements, 293, ACCOUNTS, MAPPINGS, CATALOG, K
		)
		totals = {r["code"]: r["total"] for r in table}
		self.assertEqual(totals, {"OPENING": 0, "PROFIT": 293, "OCI": 80, "OWNERS": 950, "CLOSING": 1323})

	def test_year_end_closing_does_not_change_equity(self):
		"""After closing, profit sits in retained earnings, and the statement must look the same."""
		closed = rows_from([("Cash", "Retained", 293)])
		closing = position.balance_records(closed, ACCOUNTS, MAPPINGS, CATALOG)
		movements = [{"account": "Cash", "key": K, "amount": 293, "cost_center": None}]
		_c, table = position.statement_of_changes_in_equity(
			closing, movements, 293, ACCOUNTS, MAPPINGS, CATALOG, K
		)
		self.assertEqual([r["total"] for r in table], [0, 293, 0, 0, 293])


class TestMeasuresAndGroup(unittest.TestCase):
	def test_measure_reconciliation(self):
		profile = core.make_profile()
		facts = core.build_facts(split_rows(rows_from(MANUFACTURER))[0], MAPPINGS, profile, CATALOG)
		subtotals = core.compute_subtotals(facts, [K])
		measure = {
			"comparable_subtotal": "OPERATING_PROFIT",
			"items": [
				{
					"label": "Restructuring",
					"basis": "Fixed Amount",
					"amounts": {K: -100},
					"tax_rate": 20,
					"nci_percentage": 10,
				},
				{
					"label": "Disposal gain",
					"basis": "Account",
					"account": "Disposal Gain",
					"tax_method": "No Tax Effect",
				},
				{"label": "Interest", "basis": "Account", "account": "Loan Interest"},
			],
		}
		result = core.reconcile_measure(measure, facts, subtotals, [K])
		self.assertEqual(result["total"][K], 365 + 100 - 5)
		self.assertEqual(result["items"][0]["tax"][K], -20)
		self.assertEqual(result["items"][0]["nci"][K], 8)
		self.assertEqual(result["warnings"], ["Interest"])  # outside operating profit, so not removed

	def test_eliminations(self):
		entries = [
			{
				"name": "E1",
				"rows": [
					{"line_item": "OP_REV", "debit": 200, "credit": 0},
					{"line_item": "OP_COS", "debit": 0, "credit": 180},
					{"line_item": "BS_INV", "debit": 0, "credit": 20},
				],
			}
		]
		self.assertTrue(consolidate.is_balanced(entries[0]["rows"]))
		keys = ["A", consolidate.ELIMINATIONS, consolidate.GROUP]
		profile = core.make_profile()
		rows = rows_from(MANUFACTURER, "A")
		facts = core.build_facts(split_rows(rows)[0], MAPPINGS, profile, CATALOG)
		facts = consolidate.with_group_total(facts + consolidate.elimination_facts(entries, CATALOG))
		self.assertEqual(core.compute_subtotals(facts, keys)["PROFIT"][consolidate.GROUP], 273)
		records = position.balance_records(rows, ACCOUNTS, MAPPINGS, CATALOG)
		records = consolidate.with_group_total(
			records + consolidate.elimination_balance_records(entries, CATALOG)
		)
		_rows, totals = position.statement_of_financial_position(records, keys, CATALOG)
		for key in keys:
			self.assertAlmostEqual(totals["DIFFERENCE"][key], 0)


class TestPeriods(unittest.TestCase):
	def test_quarters_with_comparative(self):
		periods = core.build_periods(date(2027, 1, 1), date(2027, 12, 31), "Quarterly", 1)
		self.assertEqual(len(periods), 8)
		self.assertEqual(
			(periods[1]["from_date"], periods[1]["to_date"]), (date(2027, 4, 1), date(2027, 6, 30))
		)
		self.assertEqual(periods[4]["to_date"], date(2026, 3, 31))
		self.assertEqual(len({p["key"] for p in periods}), 8)

	def test_leap_year(self):
		periods = core.build_periods(date(2029, 2, 1), date(2029, 2, 28), comparatives=1)
		self.assertEqual(periods[1]["to_date"], date(2028, 2, 29))
		periods = core.build_periods(date(2028, 1, 1), date(2028, 12, 31), "Monthly", 0)
		self.assertEqual(periods[1]["to_date"], date(2028, 2, 29))

	def test_invalid_range(self):
		with self.assertRaises(ValueError):
			core.build_periods(date(2027, 2, 1), date(2027, 1, 1))


class TestSuggestions(unittest.TestCase):
	def check(self, name, root, account_type, line, parents=(), **extra):
		result = suggest({"account_name": name, "root_type": root, "account_type": account_type}, parents)
		self.assertEqual(result["line_item"], line, (name, result))
		for key, value in extra.items():
			self.assertEqual(result.get(key), value, (name, result))
		return result

	def test_wrong_account_type_is_ignored(self):
		result = self.check(
			"محروقات", "Expense", "Bank", "OP_OTH_EXP", ("نفقات غير مباشرة",), function="Administrative"
		)
		self.assertLessEqual(result["confidence"], 60)
		self.assertIn("ignored", result["reason"])

	def test_arabic_and_english(self):
		self.check("زكاة ", "Expense", "Indirect Expense", "TAX_ZAKAT")
		self.check("مصروف اهلاك سيارات", "Expense", "Expense Account", "OP_DEP", nature="Depreciation")
		self.check(
			"أجور ومرتبات وما في حكمها",
			"Expense",
			"Expense Account",
			"OP_EMP",
			("النفقات المباشرة",),
			function="Cost of Sales",
		)
		self.check("أرباح / خسائر الناتجة عن صرف العملة", "Expense", "", "OP_FX")
		self.check("مردودات المبيعات", "Income", "Bank", "OP_REV")
		self.check("Interest on Lease Liabilities", "Expense", "", "FIN_LEASE")
		self.check("Loan from Bank", "Liability", "", "BS_BORR_C")
		self.check("Main Bank", "Asset", "Bank", "BS_CASH")
		self.check("Trade Debtors", "Asset", "Receivable", "BS_TR")
		self.check("Software", "Asset", "Fixed Asset", "BS_INTANG")

	def test_common_names_without_an_account_type(self):
		self.check("المخزون", "Asset", "", "BS_INV")
		self.check("بضاعة بالطريق", "Asset", "", "BS_INV")
		self.check("Employee Advances", "Asset", "", "BS_TR")
		self.check("VAT 15%", "Liability", "", "BS_TP")
		self.check("رواتب واجبة الدفع", "Liability", "", "BS_TP")
		self.check("أجهزة كمبيوتر وطابعات وبرامج", "Asset", "Fixed Asset", "BS_PPE")
		self.check("Computer Software", "Asset", "Fixed Asset", "BS_INTANG")
		self.check("عمولات بنكية", "Expense", "", "OP_OTH_EXP", function="Administrative")
		self.check("عمولة المبيعات", "Expense", "", "OP_SELL")
		self.check("خصم مسموح به", "Income", "", "OP_REV")

	def test_broad_parent_is_low_confidence(self):
		result = self.check("Site Works", "Asset", "", "BS_FA_NC", ("Investments",))
		self.assertLess(result["confidence"], 50)
		result = self.check("Deferred Obligations", "Liability", "", "BS_BORR_C", ("Loans",))
		self.assertLess(result["confidence"], 50)

	def test_entry_counts_in_one_period_only(self):
		day = datetime.date
		quarters = [
			{"from_date": day(2026, m, 1), "to_date": to}
			for m, to in (
				(1, day(2026, 3, 31)),
				(4, day(2026, 6, 30)),
				(7, day(2026, 9, 30)),
				(10, day(2026, 12, 31)),
			)
		]
		year = {"from_date": day(2026, 1, 1), "to_date": day(2026, 12, 31)}
		count = lambda *dates: sum(core.entry_applies(*dates, p) for p in [*quarters, year])
		for period in [*quarters, year]:
			self.assertEqual(count(period["from_date"], period["to_date"]), 1)
		# a quarterly entry is left out of the year, and the report can say so
		first = (day(2026, 1, 1), day(2026, 3, 31))
		self.assertFalse(core.entry_applies(*first, year))
		self.assertTrue(core.entry_overlaps(*first, year))
		self.assertFalse(core.entry_overlaps(*first, quarters[1]))
		# without a period start, the date decides
		self.assertEqual(count(None, day(2026, 5, 10)), 2)

	def test_every_suggestion_exists(self):
		from ifrs18.engine import suggest as module

		for rules in module.RULES.values():
			for _keywords, line, extra in rules:
				self.assertIn(line, CATALOG)
				for field in ("oci_line", "cash_flow_line"):
					self.assertIn(extra.get(field, line), CATALOG)
		for line in (*module.TYPE_LINES.values(), *module.ROOT_FALLBACK.values()):
			self.assertIn(line, CATALOG)


if __name__ == "__main__":
	unittest.main()
