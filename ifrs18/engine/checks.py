# Copyright (c) 2026, ifrs18 contributors
# License: GNU General Public License v3. See license.txt

"""Tests prepared statements against the requirements of IFRS 18. Pure Python, no Frappe.

``evaluate`` receives plain figures and returns one result for each requirement. The results show what the
app can test. They are a review aid, not a certificate of compliance.
"""

from ifrs18.engine import advisor

PASS, FAIL, JUDGEMENT, NOT_APPLICABLE = "Pass", "Fail", "Needs Your Judgement", "Does Not Apply"
ORDER = (FAIL, JUDGEMENT, PASS, NOT_APPLICABLE)

# code: (paragraph, requirement, where to fix it)
CHECKS = {
	"classified": (
		"47, 52",
		"Every income and expense is classified in a category",
		("Report", "IFRS 18 Readiness and Exceptions"),
	),
	"approved": (
		"Internal control",
		"A reviewer approved every classification in use",
		("List", "IFRS 18 Account Mapping"),
	),
	"activities": (
		"49-51, B30-B41",
		"Main business activities are assessed and the evidence is recorded",
		("Profile", None),
	),
	"answers": (
		"49-51, 65, 78",
		"The profile still agrees with the guided setup answers",
		("Profile", None),
	),
	"subtotals": (
		"69-72",
		"Categories add up to the profit in the ledger",
		("Report", "IFRS 18 Statement of Profit or Loss"),
	),
	"prohibited": (
		"73-74",
		"The subtotal before financing and income taxes is presented only when allowed",
		("Profile", None),
	),
	"customer_financing": (
		"65-66",
		"Borrowing costs of a lender are identified as related to customers or not",
		("List", "IFRS 18 Account Mapping"),
	),
	"exchange": (
		"B65-B68",
		"Exchange differences follow the item that caused them",
		("Report", "IFRS 18 Readiness and Exceptions"),
	),
	"expense_lines": (
		"78, B80",
		"Operating expenses are analysed by nature, function or both",
		("List", "IFRS 18 Account Mapping"),
	),
	"cost_of_sales": (
		"82(a)",
		"Cost of sales has its own line when expenses are shown by function",
		("List", "IFRS 18 Account Mapping"),
	),
	"natures": (
		"83",
		"Expenses by nature can be disclosed for every operating expense",
		("Report", "IFRS 18 Operating Expenses by Nature"),
	),
	"labels": (
		"41-43, B26",
		"Large amounts do not hide behind the label Other",
		("List", "IFRS 18 Line Item"),
	),
	"comparatives": (
		"31-32",
		"Comparative figures are available for the previous year",
		("Report", "IFRS 18 Statement of Profit or Loss"),
	),
	"oci": (
		"88-89",
		"Other comprehensive income has a line for each component",
		("List", "IFRS 18 Account Mapping"),
	),
	"position": (
		"103-104",
		"The statement of financial position is complete and balances",
		("Report", "IFRS 18 Statement of Financial Position"),
	),
	"cash_flow": (
		"IAS 7.18, 20",
		"Cash flows start from operating profit and agree with the change in cash",
		("Report", "IFRS 18 Statement of Cash Flows"),
	),
	"measures": (
		"117-125",
		"Management-defined performance measures are identified and reconciled",
		("Report", "IFRS 18 Performance Measure Reconciliation"),
	),
	"first_application": (
		"C1-C2",
		"The first year of application is set and early application is disclosed",
		("Profile", None),
	),
	"transition": (
		"C3",
		"The previous year is reconciled from IAS 1 to IFRS 18",
		("Report", "IFRS 18 Transition Reconciliation"),
	),
	"eliminations": (
		"IFRS 10.B86",
		"Transactions between group companies are eliminated",
		("Report", "IFRS 18 Intercompany Matching"),
	),
	"notes": (
		"51, 83, 121-123, C3",
		"The notes on presentation are written and approved",
		("List", "IFRS 18 Note"),
	),
}

DETAILS = {
	"ok": "No exceptions found.",
	"no_profile": "The company has no IFRS 18 profile.",
	"unmapped": "{0} accounts are not mapped.",
	"unapproved": "{0} accounts have no approved mapping.",
	"changed_settings": "{0} settings changed after the last review. Have the basis of presentation note approved again.",
	"no_evidence": "No reasons are recorded for the decision on main business activities.",
	"unsure": "The guided setup contains answers marked as not sure.",
	"no_answers": "The guided setup has not been completed.",
	"stale_answers": "{0} answers no longer agree with the profile. Run the guided setup again.",
	"difference": "The difference is {0}.",
	"unmapped_difference": "{0} accounts are not mapped. The difference is {1}.",
	"prohibited": "The subtotal is left out, as the chosen policy requires.",
	"allowed": "The chosen policies allow the subtotal.",
	"not_lender": "The company does not lend to customers as a main business.",
	"no_relation": "{0} borrowing cost accounts have no answer. They are shown in operating.",
	"fx_policy": "The company uses the exception for undue cost or effort. Keep the evidence.",
	"fx_unclear": "{0} vouchers have more than one possible cause and are shown in operating.",
	"no_function": "{0} expense accounts have no function.",
	"by_nature": "Expenses are shown by nature.",
	"no_cost_of_sales": "No cost of sales was found. Confirm that this is right for the business.",
	"no_nature": "{0} expense accounts have no nature.",
	"capitalised": "Describe costs that are capitalised into inventory or assets. The app does not trace them.",
	"vague": "More than 10% of operating expenses: {0}",
	"no_comparatives": "The ledger has no income or expenses in the previous year.",
	"no_oci": "The company has no other comprehensive income.",
	"oci_missing": "{0} equity accounts have no other comprehensive income line.",
	"no_measures": "Confirm that the company publishes no profit measures of its own.",
	"measures_declared_none": "The guided setup records that no such measures are published.",
	"measures_missing": "The company publishes its own measures, but none are set up.",
	"measure_warnings": "{0} reconciling items are not part of the starting subtotal.",
	"early": "Disclose that IFRS 18 is applied early.",
	"before_first": "The period starts before the first year of application.",
	"not_first_year": "This is needed in the first year of application only.",
	"no_caption": "{0} accounts have no IAS 1 caption.",
	"compare_issued": "Compare the IAS 1 figures with your issued statements.",
	"not_group": "The company is not a group.",
	"no_eliminations": "No submitted eliminations exist for this period.",
	"check_matching": "{0} eliminations are submitted. Check that the intercompany report shows no differences.",
	"notes_missing": "Not written yet: {0}",
	"notes_draft": "Waiting for approval: {0}",
}


def evaluate(c):
	"""Return ``[{"code", "result", "detail", "args"}]`` with failures first.

	``c`` is a dictionary of plain figures. ``engine/reports.py`` shows every key.
	"""
	results = []

	def add(code, result, detail="ok", *args):
		results.append({"code": code, "result": result, "detail": detail, "args": args})

	def test(code, count, detail, failed=FAIL):
		"""Pass when ``count`` is zero."""
		add(code, failed, detail, count) if count else add(code, PASS)

	answers = c["answers"]
	test("classified", c["unmapped_result"], "unmapped")
	if c["unapproved"]:
		add("approved", FAIL, "unapproved", c["unapproved"])
	else:
		test("approved", c["changed_settings"], "changed_settings", JUDGEMENT)

	if not c["profile_exists"]:
		add("activities", FAIL, "no_profile")
	elif advisor.UNSURE in answers.values():
		add("activities", JUDGEMENT, "unsure")
	elif not c["has_evidence"]:
		add("activities", JUDGEMENT, "no_evidence")
	else:
		add("activities", PASS)

	if not answers:
		add("answers", JUDGEMENT, "no_answers")
	else:
		test("answers", c["stale_answers"], "stale_answers", JUDGEMENT)

	different = lambda value: abs(value) >= 0.01
	if different(c["profit_difference"]):
		add("subtotals", FAIL, "difference", c["profit_difference"])
	else:
		add("subtotals", PASS)
	add("prohibited", PASS, "prohibited" if c["subtotal_prohibited"] else "allowed")

	if not c["provides_financing"]:
		add("customer_financing", NOT_APPLICABLE, "not_lender")
	else:
		test("customer_financing", c["borrowings_without_relation"], "no_relation", JUDGEMENT)

	if not c["traces_exchange"]:
		add("exchange", JUDGEMENT, "fx_policy")
	else:
		test("exchange", c["unclear_exchange"], "fx_unclear", JUDGEMENT)

	if c["presentation"] == "By Nature":
		add("expense_lines", PASS, "by_nature")
		add("cost_of_sales", NOT_APPLICABLE, "by_nature")
		add("natures", NOT_APPLICABLE, "by_nature")
	else:
		test("expense_lines", c["without_function"], "no_function")
		if c["has_cost_of_sales"]:
			add("cost_of_sales", PASS)
		else:
			add("cost_of_sales", JUDGEMENT, "no_cost_of_sales")
		if c["without_nature"]:
			add("natures", FAIL, "no_nature", c["without_nature"])
		else:
			add("natures", JUDGEMENT, "capitalised")

	if c["vague_lines"]:
		add("labels", JUDGEMENT, "vague", ", ".join(c["vague_lines"]))
	else:
		add("labels", PASS)
	if c["has_comparatives"]:
		add("comparatives", PASS)
	else:
		add("comparatives", JUDGEMENT, "no_comparatives")

	if not c["oci_accounts"]:
		add("oci", NOT_APPLICABLE, "no_oci")
	else:
		test("oci", c["oci_without_line"], "oci_missing")

	for code, unmapped, difference in (
		("position", c["unmapped_balance"], c["position_difference"]),
		("cash_flow", 0, c["cash_difference"]),
	):
		if unmapped and different(difference):
			add(code, FAIL, "unmapped_difference", unmapped, difference)
		elif unmapped:
			add(code, FAIL, "unmapped", unmapped)
		elif different(difference):
			add(code, FAIL, "difference", difference)
		else:
			add(code, PASS)

	published = answers.get("publishes_measures")
	if c["measures"]:
		test("measures", c["measure_warnings"], "measure_warnings")
	elif published == advisor.YES:
		add("measures", FAIL, "measures_missing")
	elif published == advisor.NO:
		add("measures", PASS, "measures_declared_none")
	else:
		add("measures", JUDGEMENT, "no_measures")

	if not c["profile_exists"]:
		add("first_application", FAIL, "no_profile")
	elif c["before_first_year"]:
		add("first_application", JUDGEMENT, "before_first")
	elif c["early_application"]:
		add("first_application", JUDGEMENT, "early")
	else:
		add("first_application", PASS)

	if not c["is_first_year"]:
		add("transition", NOT_APPLICABLE, "not_first_year")
	elif c["without_caption"]:
		add("transition", FAIL, "no_caption", c["without_caption"])
	else:
		add("transition", JUDGEMENT, "compare_issued")

	if not c["is_group"]:
		add("eliminations", NOT_APPLICABLE, "not_group")
	elif not c["eliminations"]:
		add("eliminations", FAIL, "no_eliminations")
	else:
		add("eliminations", JUDGEMENT, "check_matching", c["eliminations"])

	if c["notes_missing"]:
		add("notes", FAIL, "notes_missing", ", ".join(c["notes_missing"]))
	elif c["notes_draft"]:
		add("notes", JUDGEMENT, "notes_draft", ", ".join(c["notes_draft"]))
	else:
		add("notes", PASS)

	position = {code: index for index, code in enumerate(CHECKS)}
	return sorted(results, key=lambda r: (ORDER.index(r["result"]), position[r["code"]]))


def all_texts():
	"""Every text a user sees, for the translation test."""
	texts = {title for _paragraph, title, _target in CHECKS.values()} | set(DETAILS.values())
	return texts | {PASS, FAIL, JUDGEMENT, NOT_APPLICABLE, "Internal control"}
