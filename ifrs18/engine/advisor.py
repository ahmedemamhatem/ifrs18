# Copyright (c) 2026, ifrs18 contributors
# License: GNU General Public License v3. See license.txt

"""Guided setup: plain questions, a recommended policy for each answer, and the reason. Pure Python, no Frappe.

The answers are stored on the company profile as evidence of the judgement. The user confirms every
recommendation before it is saved.
"""

from datetime import date

YES, NO, UNSURE = "Yes", "No", "Not Sure"
YES_NO = (YES, NO, UNSURE)
BY_DEPARTMENT, BY_TYPE, BOTH = "By department", "By type of cost", "Some of each"
ZAKAT_TAX, ZAKAT_OPERATING, ZAKAT_NONE = "With income tax", "Inside operating expenses", "No zakat"
MANDATORY_FROM = date(2027, 1, 1)

# code, paragraph, question, answers, the answer that shows the question ("" = always)
QUESTIONS = (
	{
		"code": "invests_in_financial_assets",
		"paragraph": "49-50, B30-B41",
		"question": "Does the company invest in shares, funds, loans or deposits as a main business, like an investment company or insurer?",
		"options": YES_NO,
	},
	{
		"code": "invests_in_property",
		"paragraph": "49-50, B30-B41",
		"question": "Does the company own property mainly to earn rent or gains, as a main business?",
		"options": YES_NO,
	},
	{
		"code": "provides_financing",
		"paragraph": "49-50, B30-B41",
		"question": "Does the company lend to customers as a main business? Normal credit terms on sales do not count.",
		"options": YES_NO,
	},
	{
		"code": "cash_relates_to_financing",
		"paragraph": "56",
		"question": "Does the company hold its cash mainly to support lending to customers?",
		"options": YES_NO,
		"parent": "provides_financing",
	},
	{
		"code": "keep_subtotal",
		"paragraph": "65-66, 73",
		"question": "Do you want to keep the subtotal before financing and income taxes, by showing other borrowing costs in financing?",
		"options": (YES, NO),
		"parent": "provides_financing",
	},
	{
		"code": "cost_view",
		"paragraph": "78, B80",
		"question": "How does management review operating costs?",
		"options": (BY_DEPARTMENT, BY_TYPE, BOTH),
	},
	{
		"code": "can_trace_fx",
		"paragraph": "B65-B68",
		"question": "Can exchange differences be traced to the invoices, loans or balances that caused them, without undue cost or effort?",
		"options": YES_NO,
	},
	{
		"code": "zakat",
		"paragraph": "67",
		"question": "Where do your last issued statements show zakat?",
		"options": (ZAKAT_TAX, ZAKAT_OPERATING, ZAKAT_NONE),
	},
	{
		"code": "publishes_measures",
		"paragraph": "117-120",
		"question": "Does the company publish its own profit measures, such as adjusted profit or EBITDA, outside the financial statements?",
		"options": YES_NO,
	},
)
BY_CODE = {q["code"]: q for q in QUESTIONS}

REASONS = {
	"activity_yes": "Income from this activity is part of the main business, so it belongs in operating profit.",
	"activity_no": "This is not a main business, so the general rules for investing and financing apply.",
	"activity_unsure": "Treated as No for now. Decide this with your auditor before you issue statements.",
	"cash_yes": "Income on cash that supports customer lending belongs in operating profit.",
	"cash_no": "Income on cash follows the policy for borrowings that do not relate to customers.",
	"keep_yes": "Other borrowing costs stay in financing, and the subtotal can be presented.",
	"keep_no": "All borrowing costs go to operating. The standard then does not allow the subtotal.",
	"function": "Cost of sales and departments match how costs are managed. A note on expenses by nature is then required.",
	"nature": "Types of cost match how costs are managed. No allocation is needed and the note on expenses by nature does not apply.",
	"mixed": "Each expense keeps the line chosen in its mapping. A note on expenses by nature is then required.",
	"fx_yes": "Each exchange difference follows the item that caused it.",
	"fx_no": "Exchange differences go to operating. Keep evidence that tracing needs undue cost or effort.",
	"zakat_tax": "Zakat stays with income taxes, as in your issued statements.",
	"zakat_operating": "Zakat stays in operating profit, as in your issued statements. Agree this with your auditor.",
	"zakat_none": "The default applies and has no effect without a zakat account.",
	"measures_yes": "Create a performance measure for each one. A note with a reconciliation is required.",
	"measures_no": "No note on performance measures is needed.",
	"measures_unsure": "Check press releases, investor presentations and the annual report.",
}


def is_asked(question, answers):
	parent = question.get("parent")
	return not parent or answers.get(parent) == YES


def recommend(answers):
	"""Return one recommendation for each question asked: code, answer, field, value and reason code."""
	result = []

	def add(code, reason, field=None, value=None):
		result.append(
			{
				"code": code,
				"answer": answers[code],
				"field": field,
				"value": value,
				"reason": reason,
				"paragraph": BY_CODE[code]["paragraph"],
			}
		)

	for question in QUESTIONS:
		code, answer = question["code"], answers.get(question["code"])
		if not is_asked(question, answers):
			continue
		if answer not in question["options"]:
			raise ValueError(code)
		suffix = {YES: "yes", NO: "no", UNSURE: "unsure"}.get(answer)
		if code in ("invests_in_financial_assets", "invests_in_property", "provides_financing"):
			add(code, f"activity_{suffix}", code, int(answer == YES))
		elif code == "cash_relates_to_financing":
			add(
				code,
				"activity_unsure" if answer == UNSURE else f"cash_{suffix}",
				code,
				int(answer == YES),
			)
		elif code == "keep_subtotal":
			add(
				code,
				f"keep_{suffix}",
				"unrelated_financing_policy",
				"Financing" if answer == YES else "Operating",
			)
		elif code == "cost_view":
			reason, value = {
				BY_DEPARTMENT: ("function", "By Function"),
				BY_TYPE: ("nature", "By Nature"),
				BOTH: ("mixed", "Mixed"),
			}[answer]
			add(code, reason, "expense_presentation", value)
		elif code == "can_trace_fx":
			traced = answer != NO
			add(
				code,
				"fx_yes" if traced else "fx_no",
				"fx_policy",
				"Trace to Source" if traced else "Operating (Undue Cost or Effort)",
			)
		elif code == "zakat":
			reason = {
				ZAKAT_TAX: "zakat_tax",
				ZAKAT_OPERATING: "zakat_operating",
				ZAKAT_NONE: "zakat_none",
			}[answer]
			add(
				code,
				reason,
				"zakat_treatment",
				"Operating" if answer == ZAKAT_OPERATING else "Income Taxes",
			)
		elif code == "publishes_measures":
			add(code, f"measures_{suffix}")
	return result


def profile_values(answers):
	return {r["field"]: r["value"] for r in recommend(answers) if r["field"]}


def find_mismatches(answers, profile):
	"""Questions whose recorded answer no longer agrees with the profile."""
	try:
		recommendations = recommend(answers)
	except ValueError:
		return []
	return [r["code"] for r in recommendations if r["field"] and (profile.get(r["field"]) or 0) != r["value"]]


def all_texts():
	"""Every text a user sees, for the translation test."""
	texts = {q["question"] for q in QUESTIONS} | set(REASONS.values())
	return texts | {option for q in QUESTIONS for option in q["options"]}
