# Copyright (c) 2026, ifrs18 contributors
# License: GNU General Public License v3. See license.txt

"""Tests of the review features. They need no site: python -m unittest ifrs18.tests.test_review"""

import random
import re
import unittest

from ifrs18.engine import advisor, alerts, checks, consolidate, core, evidence, intercompany, notes
from ifrs18.engine.suggest import suggest

CATALOG = core.build_catalog(core.load_standard_lines())


def entries(voucher_type, count, party_type=None, subtype=None):
	return {"voucher_type": voucher_type, "party_type": party_type, "subtype": subtype, "entries": count}


class TestEvidence(unittest.TestCase):
	def draft(self, name, root="Expense", approved=(), usage=(), **values):
		account = {"account_name": name, "root_type": root, **values}
		return evidence.improve(suggest(account), account, (), evidence.build_memory(approved), usage)

	def test_same_name_in_another_company_is_learned(self):
		approved = [
			{
				"account_name": "Site Costs 01",
				"root_type": "Expense",
				"line_item": "OP_COS",
				"function": "Cost of Sales",
			}
		]
		draft = self.draft("Site costs - 02", approved=approved)
		self.assertEqual((draft["line_item"], draft["function"]), ("OP_COS", "Cost of Sales"))
		self.assertGreaterEqual(draft["confidence"], 90)
		self.assertIn("approved before", draft["reason"])
		# an income account with the same name is something else
		self.assertNotEqual(self.draft("Site costs", "Income", approved)["line_item"], "OP_COS")

	def test_disagreeing_decisions_are_not_learned(self):
		approved = [
			{"account_name": "Misc", "root_type": "Expense", "line_item": line}
			for line in ("OP_ADMIN", "OP_SELL")
		]
		self.assertEqual(self.draft("Misc", approved=approved)["reason"], suggest_reason("Misc"))

	def test_group_is_learned_from_three_approvals(self):
		approved = [
			{
				"account_name": f"X{chr(97 + i)}",
				"root_type": "Expense",
				"parent_account": "G",
				"line_item": "OP_RND",
			}
			for i in range(3)
		]
		self.assertEqual(self.draft("Q", approved=approved, parent_account="G")["line_item"], "OP_RND")
		self.assertNotEqual(self.draft("Q", approved=approved[:2], parent_account="G")["line_item"], "OP_RND")

	def test_usage_decides_when_the_name_says_nothing(self):
		draft = self.draft("Q", usage=[entries("Journal Entry", 12, subtype="Depreciation Entry")])
		self.assertEqual((draft["line_item"], draft["nature"]), ("OP_DEP", "Depreciation"))
		draft = self.draft("Q", "Asset", usage=[entries("Sales Invoice", 9, "Customer")])
		self.assertEqual(draft["line_item"], "BS_TR")
		self.assertLess(
			self.draft("Q", "Asset", usage=[entries("Sales Invoice", 2, "Customer")])["confidence"], 50
		)

	def test_usage_that_disagrees_lowers_confidence(self):
		plain = self.draft("Salaries")
		draft = self.draft("Salaries", usage=[entries("Stock Entry", 50)])
		self.assertEqual(draft["line_item"], plain["line_item"])
		self.assertLess(draft["confidence"], 70)
		agreed = self.draft("Cost of goods sold", usage=[entries("Delivery Note", 50)])
		self.assertGreater(agreed["confidence"], self.draft("Cost of goods sold")["confidence"])

	def test_usage_lines_exist_and_fit_the_root(self):
		for root, _feature, line, others, _reason in evidence.USAGE_RULES:
			for code in (line, *others):
				is_result = CATALOG[code]["statement"] == "Profit or Loss"
				self.assertEqual(is_result, root in ("Income", "Expense"), code)

	def test_use_changed(self):
		before = [entries("Purchase Invoice", 20)]
		self.assertEqual(evidence.usage_change(before, [entries("Purchase Invoice", 90)]), 0)
		self.assertEqual(evidence.usage_change(before, [entries("Stock Entry", 20)]), 1)
		self.assertIsNone(evidence.usage_change(before, [entries("Stock Entry", 3)]))


def suggest_reason(name):
	return suggest({"account_name": name, "root_type": "Expense"})["reason"]


def side(company, line, amount, kind=intercompany.RESULT, seller="A", buyer="B", source="Invoices"):
	return dict(
		company=company, line=line, amount=amount, kind=kind, seller=seller, buyer=buyer, source=source
	)


class TestIntercompany(unittest.TestCase):
	def test_matched_sale_removes_revenue_and_cost(self):
		pairs = intercompany.match([side("A", "OP_REV", -100), side("B", "OP_COS", 100)])
		self.assertEqual((pairs[0]["status"], pairs[0]["difference"]), (intercompany.MATCHED, 0))
		rows = {r["line_item"]: r for r in intercompany.draft_rows(pairs, intercompany.RESULT)}
		self.assertEqual((rows["OP_REV"]["debit"], rows["OP_COS"]["credit"]), (100, 100))
		facts = consolidate.elimination_facts([{"name": "E", "rows": list(rows.values())}], CATALOG)
		self.assertEqual(
			{f["line"]: f["amount"] for f in facts}, {"OP_REV": -100, "OP_COS": 100}
		)  # profit does not change

	def test_only_the_common_amount_is_eliminated(self):
		pairs = intercompany.match([side("A", "OP_REV", -100), side("B", "OP_COS", 90)])
		self.assertEqual(pairs[0]["status"], intercompany.DIFFERENT)
		self.assertEqual((pairs[0]["difference"], pairs[0]["eliminated"]), (-10, 90))

	def test_one_sided_is_reported_and_not_drafted(self):
		pairs = intercompany.match([side("A", "BS_TR", 70, intercompany.BALANCE)])
		self.assertEqual(pairs[0]["status"], intercompany.ONE_SIDED)
		self.assertEqual(intercompany.draft_rows(pairs, intercompany.BALANCE), [])

	def test_same_direction_is_never_eliminated(self):
		pairs = intercompany.match([side("A", "OP_REV", -100), side("B", "OP_REV", -90)])
		self.assertEqual(pairs[0]["eliminated"], 0)

	def test_balance_elimination(self):
		kind = intercompany.BALANCE
		pairs = intercompany.match([side("A", "BS_TR", 50, kind), side("B", "BS_TP", -50, kind)])
		rows = {r["line_item"]: r for r in intercompany.draft_rows(pairs, kind)}
		self.assertEqual((rows["BS_TP"]["debit"], rows["BS_TR"]["credit"]), (50, 50))

	def test_random_drafts_always_balance(self):
		rng = random.Random(18)
		for _round in range(200):
			sides = []
			for company, sign, lines in (
				("A", -1, ("OP_REV", "OP_OTH_INC", "OP_DISP")),
				("B", 1, ("OP_COS", "OP_ADMIN", "OP_SELL")),
			):
				for line in lines:
					sides.append(side(company, line, sign * rng.uniform(-50, 1000)))
			rows = intercompany.draft_rows(intercompany.match(sides), intercompany.RESULT)
			self.assertTrue(consolidate.is_balanced(rows))
			self.assertTrue(all(bool(r["debit"]) != bool(r["credit"]) for r in rows))
			self.assertTrue(all(r["debit"] >= 0 and r["credit"] >= 0 for r in rows))


class TestAlerts(unittest.TestCase):
	def test_kinds(self):
		compare = lambda current, previous: alerts.compare(current, previous, 25, 10)
		self.assertEqual(compare(100, 0), (alerts.NEW, None))
		self.assertEqual(compare(0, 100)[0], alerts.STOPPED)
		self.assertEqual(compare(-50, 100)[0], alerts.SIGN)
		self.assertEqual(compare(130, 100), (alerts.LARGE, 30))
		self.assertEqual(compare(-130, -100), (alerts.LARGE, -30))
		self.assertIsNone(compare(120, 100))
		self.assertIsNone(compare(9, 1))

	def test_largest_first(self):
		items = [{"code": c, "current": v, "previous": 100} for c, v in (("a", 150), ("b", 9000), ("c", 500))]
		found = alerts.find_changes(items, 25, 10)
		self.assertEqual([f["code"] for f in found], ["b", "c", "a"])


ANSWERS = {
	"invests_in_financial_assets": "No",
	"invests_in_property": "No",
	"provides_financing": "No",
	"cost_view": advisor.BY_DEPARTMENT,
	"can_trace_fx": "Yes",
	"zakat": advisor.ZAKAT_TAX,
	"publishes_measures": "No",
}


class TestAdvisor(unittest.TestCase):
	def test_ordinary_company_gets_the_defaults(self):
		values = advisor.profile_values(ANSWERS)
		self.assertEqual({**core.DEFAULT_PROFILE, **values}, core.DEFAULT_PROFILE)

	def test_lender(self):
		answers = {
			**ANSWERS,
			"provides_financing": "Yes",
			"cash_relates_to_financing": "No",
			"keep_subtotal": "No",
		}
		profile = core.make_profile(advisor.profile_values(answers))
		self.assertTrue(core.is_pbfit_prohibited(profile))
		self.assertRaises(ValueError, advisor.recommend, {**ANSWERS, "provides_financing": "Yes"})

	def test_every_question_must_be_answered_with_a_known_option(self):
		self.assertRaises(ValueError, advisor.recommend, {})
		self.assertRaises(ValueError, advisor.recommend, {**ANSWERS, "zakat": "<b>"})

	def test_mismatch(self):
		self.assertEqual(advisor.find_mismatches(ANSWERS, core.DEFAULT_PROFILE), [])
		changed = {**core.DEFAULT_PROFILE, "provides_financing": 1}
		self.assertEqual(advisor.find_mismatches(ANSWERS, changed), ["provides_financing"])


GOOD = {
	"answers": ANSWERS,
	"profile_exists": True,
	"has_evidence": True,
	"traces_exchange": True,
	"presentation": "By Function",
	"has_cost_of_sales": True,
	"has_comparatives": True,
	"is_first_year": True,
	"vague_lines": [],
	"notes_missing": [],
	"notes_draft": [],
	**dict.fromkeys(
		(
			"unmapped_result unapproved changed_settings stale_answers profit_difference subtotal_prohibited "
			"provides_financing borrowings_without_relation unclear_exchange without_function without_nature "
			"oci_accounts oci_without_line unmapped_balance position_difference cash_difference measures "
			"measure_warnings before_first_year early_application without_caption is_group eliminations"
		).split(),
		0,
	),
}


class TestChecks(unittest.TestCase):
	def results(self, **changes):
		return {r["code"]: r for r in checks.evaluate({**GOOD, **changes})}

	def test_every_check_gives_one_result(self):
		for changes in ({}, {"presentation": "By Nature"}, {"profile_exists": False, "answers": {}}):
			results = checks.evaluate({**GOOD, **changes})
			self.assertEqual(sorted(r["code"] for r in results), sorted(checks.CHECKS))
			for result in results:
				text = checks.DETAILS[result["detail"]]
				self.assertEqual(len(re.findall(r"\{\d\}", text)), len(result["args"]), result["code"])

	def test_good_company_has_no_failure(self):
		self.assertNotIn(checks.FAIL, {r["result"] for r in self.results().values()})

	def test_failures(self):
		for change, code in (
			({"unmapped_result": 2}, "classified"),
			({"unapproved": 1}, "approved"),
			({"profit_difference": 5.0}, "subtotals"),
			({"position_difference": -3.0}, "position"),
			({"unmapped_balance": 1}, "position"),
			({"cash_difference": 1.0}, "cash_flow"),
			({"without_nature": 1}, "natures"),
			({"without_caption": 1}, "transition"),
			({"is_group": 1}, "eliminations"),
			({"notes_missing": ["x"]}, "notes"),
			({"answers": {**ANSWERS, "publishes_measures": "Yes"}}, "measures"),
		):
			self.assertEqual(self.results(**change)[code]["result"], checks.FAIL, change)

	def test_judgement_is_never_a_pass(self):
		for change, code in (
			({"has_evidence": False}, "activities"),
			({"answers": {**ANSWERS, "invests_in_property": "Not Sure"}}, "activities"),
			({"traces_exchange": False}, "exchange"),
			({"early_application": True}, "first_application"),
			({"changed_settings": 2}, "approved"),
			({"notes_draft": ["x"]}, "notes"),
		):
			self.assertEqual(self.results(**change)[code]["result"], checks.JUDGEMENT, change)

	def test_failures_come_first(self):
		order = [checks.ORDER.index(r["result"]) for r in checks.evaluate({**GOOD, "unmapped_result": 1})]
		self.assertEqual(order, sorted(order))


NAME = {"en": "Administrative", "ar": "إدارية"}
DATA = {
	"company": "A & <B>",
	"currency": "SAR",
	"period": "2027",
	"prior": "2026",
	"profile": {**core.DEFAULT_PROFILE, "provides_financing": 1},
	"evidence": "<script>alert(1)</script>",
	"subtotal_prohibited": True,
	"has_zakat": True,
	"early": True,
	"columns": [("c", "2027"), ("p", "2026")],
	"natures": [{"nature": "Depreciation", "values": {"c": 1234.5, "p": 0}, "lines": [NAME]}],
	"measures": [
		{
			"name": "Adjusted <i>",
			"texts": [("communicates", "x"), ("measure_changes", "")],
			"start_label": "Operating profit or loss",
			"start": 10,
			"total": 12,
			"items": [{"label": "Fire", "adjustment": 2, "tax": -1, "nci": 0}],
		}
	],
	"transition": [{"caption": "Revenue", "line": NAME, "amount": -5}],
}


class TestNotes(unittest.TestCase):
	def test_languages_have_the_same_texts(self):
		self.assertEqual(set(notes.TEXT["en"]), set(notes.TEXT["ar"]))
		for key, english in notes.TEXT["en"].items():
			names = lambda text: set(re.findall(r"\{(\w+)\}", text)) - {"q"}
			self.assertEqual(names(english), names(notes.TEXT["ar"][key]), key)
			self.assertEqual(notes.has_open_parts(english), notes.has_open_parts(notes.TEXT["ar"][key]), key)

	def test_every_note_is_written_and_escaped(self):
		for note_type in notes.NOTE_TYPES:
			for lang in ("en", "ar"):
				text = notes.write(note_type, lang, DATA, lambda value, lang: value)
				self.assertGreater(len(text), 100)
				for tag in ("<script", "<B>", "<i>", "{"):
					self.assertNotIn(tag, text, (note_type, lang))
				self.assertEqual("direction: rtl" in text, lang == "ar")

	def test_figures(self):
		text = notes.write(notes.NATURE, "en", DATA, lambda value, lang: value)
		self.assertIn("1,234.50", text)
		self.assertEqual((notes.money(-5), notes.money(0.001)), ("(5.00)", "-"))

	def test_required(self):
		profile = core.make_profile()
		self.assertEqual(notes.required_notes(profile, False, False), [notes.BASIS, notes.NATURE])
		profile = core.make_profile({"expense_presentation": "By Nature", "invests_in_property": 1})
		self.assertEqual(
			notes.required_notes(profile, True, True),
			[notes.BASIS, notes.ACTIVITIES, notes.MEASURES, notes.TRANSITION],
		)


if __name__ == "__main__":
	unittest.main()
