# Copyright (c) 2026, ifrs18 contributors
# License: GNU General Public License v3. See license.txt

"""Compliance check, unusual movements, intercompany matching and the figures for the notes."""

import json
from collections import defaultdict
from datetime import timedelta

import frappe
from frappe import _
from frappe.utils import cint, flt, formatdate, getdate

from ifrs18.approval import check_not_restricted
from ifrs18.engine import advisor, alerts, checks, core, evidence, group_gl, intercompany, notes, position
from ifrs18.engine.gl import Ledger, get_periods, get_usage_since_approval
from ifrs18.engine.reports import (
	amount_column,
	build_message,
	compute_cash_flows,
	currency_of,
	get_eliminations,
	get_group,
	get_measures,
	keys_of,
	line_label,
	vague_lines,
)

RESULT_COLOURS = {
	checks.FAIL: "Red",
	checks.JUDGEMENT: "Orange",
	checks.PASS: "Green",
	checks.NOT_APPLICABLE: "Grey",
}


def text_column(fieldname, label, width, **values):
	return {"fieldname": fieldname, "label": label, "fieldtype": "Data", "width": width, **values}


def count_cards(data, colours):
	counts = {level: sum(row["level"] == level for row in data) for level in colours}
	return [
		{
			"label": _(level),
			"value": counts[level],
			"datatype": "Int",
			"indicator": colour if counts[level] else "Green",
		}
		for level, colour in colours.items()
	]


# --------------------------------------------------------------------------- compliance


def first_year(profile, period):
	"""Return ``(is_first_year, starts_before)`` for the period."""
	first = profile.get("first_application_date")
	if not first:
		return False, False
	first = getdate(first)
	end = core.shift_months(first, 12) - timedelta(days=1)
	return first <= period["from_date"] <= end, period["from_date"] < first


def note_status(company, period, needed):
	found = {
		row.note_type: row.docstatus
		for row in frappe.get_all(
			"IFRS 18 Note",
			filters={
				"company": company,
				"from_date": period["from_date"],
				"to_date": period["to_date"],
				"docstatus": ["<", 2],
			},
			fields=["note_type", "docstatus"],
			order_by="docstatus asc",
		)
	}
	missing = [_(n) for n in needed if n not in found]
	return missing, [_(n) for n in needed if found.get(n) == 0]


def count_changed_settings(company, period, approvals):
	"""Settings that move figures but need no approval of their own, changed after the last review.

	The review is the approved note on the basis of presentation, or else the last approved mapping.
	"""
	reviewed = (
		frappe.get_all(
			"IFRS 18 Note",
			filters={
				"company": company,
				"note_type": notes.BASIS,
				"from_date": period["from_date"],
				"to_date": period["to_date"],
				"docstatus": 1,
			},
			pluck="modified",
			order_by="modified desc",
			limit=1,
		)
		or sorted(approvals)[-1:]
	)
	if not reviewed:
		return 0
	deleted = frappe.get_all(
		"Deleted Document",
		filters={
			"deleted_doctype": ["in", ["IFRS 18 Function Rule", "IFRS 18 Performance Measure"]],
			"creation": [">", reviewed[0]],
		},
		pluck="data",
		order_by="creation asc",
	)
	removed = sum(json.loads(data or "{}").get("company") == company for data in deleted)
	return removed + sum(
		frappe.db.count(doctype, {**filters, "modified": [">", reviewed[0]]})
		for doctype, filters in (
			("IFRS 18 Company Profile", {"company": company}),
			("IFRS 18 Function Rule", {"company": company}),
			("IFRS 18 Performance Measure", {"company": company}),
			("IFRS 18 Line Item", {"is_standard": 0}),
		)
	)


def compliance_figures(filters):
	filters.comparatives, filters.periodicity = 1, "Whole Period"
	periods = get_periods(filters)
	current, previous = periods
	keys, ledger = keys_of(periods), Ledger(filters.company, filters)
	profile, catalog = ledger.profile, ledger.catalog
	movements, balances = ledger.get_movements(periods), ledger.get_balances(periods)
	facts = ledger.get_facts(periods, movements)
	now = [f for f in facts if f["key"] == current["key"]]
	subtotals = core.compute_subtotals(facts, keys)

	records = position.balance_records(balances, ledger.accounts, ledger.mappings, catalog)
	records += position.reclassification_records(ledger.get_reclassifications(periods), catalog)
	_rows, balance_totals = position.statement_of_financial_position(records, keys, catalog)
	_rows, cash_totals = compute_cash_flows(ledger, periods, movements, facts, balances)

	def accounts_where(condition, source=now):
		return {f["account"] for f in source if f["account"] and condition(f)}

	is_expense_line = lambda f: catalog[f["original_line"]].get("line_group") == "Operating Expense"
	used = {f["account"] for f in now} | {
		r["account"] for r in records if r["key"] == current["key"] and abs(r["amount"]) >= 0.005
	}
	used.discard(None)
	equity = [a for a in used if (ledger.mappings.get(a) or {}).get("line_item") == "EQ_OCI"]

	measures = get_measures(filters.company, periods)
	warnings = sum(
		len(core.reconcile_measure(m, facts, subtotals, keys, profile["tax_rate"])["warnings"])
		for _doc, m in measures
	)
	is_first, before = first_year(profile, current)
	missing, draft = note_status(
		filters.company, current, notes.required_notes(profile, bool(measures), is_first)
	)
	is_group = cint(frappe.db.get_value("Company", filters.company, "is_group"))
	ledger_profit = -sum(
		r["amount"]
		for r in movements
		if r["key"] == current["key"] and ledger.is_profit_or_loss(r["account"])
	)
	largest = lambda values: max((values[k] for k in keys), key=abs)
	first = profile.get("first_application_date")
	figures = {
		"unmapped_result": len(accounts_where(lambda f: f["line"] == "OP_UNMAPPED")),
		"unmapped_balance": len(
			{r["account"] for r in records if r["account"] in used and r["line"] in core.UNMAPPED_LINES}
		),
		"unapproved": len([a for a in used if (ledger.mappings.get(a) or {}).get("status") != "Approved"]),
		"changed_settings": count_changed_settings(
			filters.company,
			current,
			[m["approved_on"] for a in used if (m := ledger.mappings.get(a)) and m.get("approved_on")],
		),
		"profile_exists": profile["exists"],
		"has_evidence": bool(profile["evidence"]),
		"answers": profile["answers"],
		"stale_answers": len(advisor.find_mismatches(profile["answers"], profile)),
		"profit_difference": subtotals["PROFIT"][current["key"]] - ledger_profit,
		"subtotal_prohibited": core.is_pbfit_prohibited(profile),
		"provides_financing": profile["provides_financing"],
		"borrowings_without_relation": len(
			accounts_where(
				lambda f: (
					catalog[f["original_line"]].get("activity_rule") == "Borrowings"
					and not (ledger.mappings.get(f["account"]) or {}).get("relates_to_customer_financing")
				)
			)
		),
		"traces_exchange": profile["fx_policy"] == "Trace to Source",
		"unclear_exchange": len(ledger.ambiguous_fx),
		"presentation": profile["expense_presentation"],
		"without_function": len(accounts_where(lambda f: is_expense_line(f) and not f["function"])),
		"without_nature": len(accounts_where(lambda f: is_expense_line(f) and not f["nature"])),
		"has_cost_of_sales": any(f["line"] == "OP_COS" for f in now),
		"vague_lines": [line_label(catalog[code]) for code, _total in vague_lines(now)],
		"has_comparatives": any(f["key"] == previous["key"] for f in facts),
		"oci_accounts": len(equity),
		"oci_without_line": len([a for a in equity if not ledger.mappings[a].get("oci_line")]),
		"position_difference": largest(balance_totals["DIFFERENCE"]),
		"cash_difference": largest(cash_totals["DIFFERENCE"]),
		"measures": len(measures),
		"measure_warnings": warnings,
		"is_first_year": is_first,
		"before_first_year": before,
		"early_application": bool(first and getdate(first) < advisor.MANDATORY_FROM),
		"without_caption": len(accounts_where(lambda f: f["ias1_caption"] == "Unmapped", facts)),
		"is_group": is_group,
		"eliminations": len(get_eliminations(filters.company, current)) if is_group else 0,
		"notes_missing": missing,
		"notes_draft": draft,
	}
	return figures, ledger, now


def compliance(filters):
	figures, ledger, facts = compliance_figures(filters)
	data = []
	for result in checks.evaluate(figures):
		paragraph, title, (target, name) = checks.CHECKS[result["code"]]
		args = [
			frappe.format_value(a, {"fieldtype": "Currency"}) if isinstance(a, float) else a
			for a in result["args"]
		]
		if target == "Profile":
			target, name = (
				("Form", filters.company) if ledger.profile["exists"] else ("List", "IFRS 18 Company Profile")
			)
		link_text = _("Company Profile") if target == "Form" else _(name)
		is_open = result["result"] in (checks.FAIL, checks.JUDGEMENT)
		data.append(
			{
				"code": result["code"],
				"level": result["result"],
				"severity": _(result["result"]),
				"requirement": _(title),
				"paragraph": _(paragraph),
				"finding": _(checks.DETAILS[result["detail"]]).format(*args),
				"open": link_text if is_open else None,
				"open_type": target if is_open else None,
				"open_name": name if is_open else None,
			}
		)
	note = _(
		"This check covers what the app can test. A pass is not a certificate of compliance. A qualified person must review the statements and notes."
	)
	return {
		"columns": [
			text_column("severity", _("Result"), 200),
			text_column("requirement", _("Requirement"), 430),
			text_column("paragraph", _("Paragraph"), 130),
			text_column("finding", _("Finding"), 430),
			text_column("open", _("Where to Fix It"), 260),
		],
		"data": data,
		"message": build_message([ledger], facts, extra=[note]),
		"summary": count_cards(data, RESULT_COLOURS),
	}


# --------------------------------------------------------------------------- movements


def movements(filters):
	filters.comparatives, filters.periodicity = 1, "Whole Period"
	periods = get_periods(filters)
	current, previous = keys_of(periods)
	ledger = Ledger(filters.company, filters)
	facts = ledger.get_facts(periods)
	records = position.balance_records(
		ledger.get_balances(periods), ledger.accounts, ledger.mappings, ledger.catalog
	)
	threshold = flt(filters.get("threshold")) or 25.0
	data = []
	for rows in (facts, records):
		table = defaultdict(lambda: {current: 0.0, previous: 0.0})
		for row in rows:
			if row["account"]:
				table[(row["account"], row["line"])][row["key"]] += row["amount"]
		items = [
			{"code": account, "line": line, "current": v[current], "previous": v[previous]}
			for (account, line), v in table.items()
		]
		by_line = defaultdict(float)
		for item in items:
			by_line[item["line"]] += item["current"]
		minimum = flt(filters.get("minimum_amount")) or alerts.default_minimum(by_line.values())
		data += alerts.find_changes(items, threshold, minimum)

	actions = {
		alerts.NEW: _("Check that the mapping is right for the new account"),
		alerts.STOPPED: _("Check whether postings are missing"),
		alerts.SIGN: _("Check for an error or a wrong mapping"),
		alerts.LARGE: _("Explain the change or correct it"),
	}
	currency = currency_of(filters.company)
	output = [
		{
			"severity": _(row["level"]),
			"level": row["level"],
			"kind": _(row["kind"]),
			"account": row["code"],
			"line": line_label(ledger.catalog[row["line"]]),
			"current": flt(row["current"], 9),
			"previous": flt(row["previous"], 9),
			"change": flt(row["change"], 9),
			"percent": flt(row["percent"], 1) if row["percent"] is not None else None,
			"action": actions[row["kind"]],
			"currency": currency,
		}
		for row in data
	]
	for account, (before, after) in sorted(get_usage_since_approval(filters.company).items()):
		moved = evidence.usage_change(before, after)
		if moved is None or moved < 0.5 or account not in ledger.accounts:
			continue
		line = (ledger.mappings.get(account) or {}).get("line_item")
		output.append(
			{
				"severity": _("High"),
				"level": "High",
				"kind": _(alerts.USE),
				"account": account,
				"line": line_label(ledger.catalog[line]) if line in ledger.catalog else None,
				"action": _(
					"Other vouchers or parties now post here. Approve the mapping again or correct it."
				),
				"currency": currency,
			}
		)
	order = {"High": 0, "Medium": 1}
	output.sort(key=lambda r: (order[r["level"]], -abs(flt(r.get("change")))))
	dates = [formatdate(p["to_date"]) for p in periods]
	return {
		"columns": [
			text_column("severity", _("Severity"), 110),
			text_column("kind", _("Finding"), 200),
			{
				"fieldname": "account",
				"label": _("Account"),
				"fieldtype": "Link",
				"options": "Account",
				"width": 260,
			},
			text_column("line", _("Line"), 260),
			amount_column("current", dates[0], 140),
			amount_column("previous", dates[1], 140),
			amount_column("change", _("Change"), 140),
			{"fieldname": "percent", "label": _("Change %"), "fieldtype": "Percent", "width": 100},
			text_column("action", _("What to Do"), 380),
		],
		"data": output,
		"message": build_message([ledger], facts),
		"summary": count_cards(output, {"High": "Red", "Medium": "Orange"}),
	}


# --------------------------------------------------------------------------- intercompany


def get_pairs(filters):
	"""Return ``(pairs, ledgers, purchases that went to assets, period)`` for one group."""
	check_not_restricted()
	filters.comparatives, filters.periodicity = 0, "Whole Period"
	period = get_periods(filters)[0]
	ledgers, _profile, _catalog = get_group(filters)
	sides, in_assets = group_gl.get_sides(ledgers, period)
	return intercompany.match(sides), ledgers, in_assets, period


def intercompany_matching(filters):
	pairs, ledgers, in_assets, period = get_pairs(filters)
	currency = currency_of(filters.company)
	levels = {
		intercompany.MATCHED: "Low",
		intercompany.DIFFERENT: "Medium",
		intercompany.ONE_SIDED: "High",
	}
	actions = {
		intercompany.MATCHED: _("Ready to eliminate"),
		intercompany.DIFFERENT: _("Agree the difference. Only the amount both recorded is eliminated."),
		intercompany.ONE_SIDED: _("Record the missing side, or mark the customer or supplier as internal"),
	}
	data = [
		{
			"severity": _(pair["status"]),
			"level": levels[pair["status"]],
			"kind": _(pair["kind"]),
			"source": _(pair["source"]),
			"seller": pair["seller"],
			"buyer": pair["buyer"],
			"seller_amount": flt(-pair["seller_amount"] if is_result(pair) else pair["seller_amount"], 2),
			"buyer_amount": flt(pair["buyer_amount"] if is_result(pair) else -pair["buyer_amount"], 2),
			"difference": flt(abs(pair["difference"]), 2),
			"eliminated": flt(pair["eliminated"], 2),
			"action": actions[pair["status"]],
			"currency": currency,
		}
		for pair in pairs
	]
	extra = []
	if in_assets:
		extra.append(
			_(
				"Purchases of {0} within the group went to inventory or other assets. Work out the unrealised profit that is still inside them and add it to the elimination."
			).format(frappe.format_value(flt(in_assets, 2), {"fieldtype": "Currency", "options": currency}))
		)
	extra.append(
		_(
			"Investments in subsidiaries, their equity and non-controlling interests are not drafted. Enter those eliminations yourself."
		)
	)
	entries = get_eliminations(filters.company, period)
	if entries:
		extra.append(_("{0} eliminations are already submitted for this period.").format(len(entries)))
	company = lambda name, label: {
		"fieldname": name,
		"label": label,
		"fieldtype": "Link",
		"options": "Company",
		"width": 200,
	}
	return {
		"columns": [
			text_column("severity", _("Status"), 210),
			text_column("kind", _("Type"), 150),
			text_column("source", _("Source"), 100),
			company("seller", _("Seller or First Company")),
			company("buyer", _("Buyer or Second Company")),
			amount_column("seller_amount", _("Recorded by First"), 150),
			amount_column("buyer_amount", _("Recorded by Second"), 150),
			amount_column("difference", _("Difference"), 130),
			amount_column("eliminated", _("To Eliminate"), 130),
			text_column("action", _("What to Do"), 400),
		],
		"data": data,
		"message": build_message(ledgers, extra=extra),
	}


def is_result(pair):
	return pair["kind"] == intercompany.RESULT


# --------------------------------------------------------------------------- notes


def note_figures(company, from_date, to_date):
	"""Everything the note writer needs. Returns ``(needed note types, data)``."""
	filters = frappe._dict(company=company, from_date=from_date, to_date=to_date, comparatives=1)
	periods = get_periods(filters)
	keys, ledger = keys_of(periods), Ledger(company, filters)
	profile, catalog = ledger.profile, ledger.catalog
	facts = ledger.get_facts(periods)
	subtotals = core.compute_subtotals(facts, keys)
	names = lambda code: {"en": catalog[code]["label"], "ar": catalog[code].get("label_ar") or code}
	span = lambda p: f"{formatdate(p['from_date'])} - {formatdate(p['to_date'])}"

	_codes, matrix = core.nature_matrix(facts, keys, catalog)
	natures = {}
	for row in matrix:
		entry = natures.setdefault(row["nature"], {"nature": row["nature"], "values": {}, "codes": set()})
		entry["values"][row["key"]] = row["total"]
		entry["codes"] |= {c for c, v in row["lines"].items() if abs(v) >= 0.005} | set(row["outside_lines"])
	for entry in natures.values():
		entry["lines"] = [names(code) for code in catalog if code in entry["codes"]]

	measures = []
	for doc, measure in get_measures(company, periods):
		result = core.reconcile_measure(measure, facts, subtotals, keys, profile["tax_rate"])
		measures.append(
			{
				"name": doc.measure_name,
				"texts": [
					("communicates", doc.description),
					("useful", doc.usefulness),
					("calculated", doc.calculation),
					("tax_method", doc.tax_effect_method),
					("measure_changes", doc.changes),
				],
				"start_label": core.SUBTOTALS[doc.comparable_subtotal],
				"start": result["start"][keys[0]],
				"total": result["total"][keys[0]],
				"items": [
					{
						"label": i["label"],
						**{part: i[part][keys[0]] for part in ("adjustment", "tax", "nci")},
					}
					for i in result["items"]
				],
			}
		)

	by_caption, _by_line = core.transition_reconciliation(facts, [keys[1]], catalog)
	is_first, _before = first_year(profile, periods[0])
	first = profile.get("first_application_date")
	data = {
		"company": company,
		"currency": currency_of(company),
		"period": span(periods[0]),
		"prior": span(periods[1]),
		"profile": profile,
		"evidence": profile["evidence"],
		"subtotal_prohibited": core.is_pbfit_prohibited(profile),
		"has_zakat": any(f["original_line"] == "TAX_ZAKAT" for f in facts),
		"columns": [(p["key"], span(p)) for p in periods],
		"natures": list(natures.values()),
		"measures": measures,
		"early": bool(first and getdate(first) < advisor.MANDATORY_FROM),
		"transition": [
			{"caption": item["caption"], "line": names(line), "amount": values[keys[1]]}
			for item in by_caption
			for line, values in item["parts"]
		],
	}
	return notes.required_notes(profile, bool(measures), is_first), data


def write_note(note_type, data):
	"""Return the English and Arabic text of one note."""
	translate = lambda text, lang: _(text, lang) if lang != "en" else text
	return {lang: notes.write(note_type, lang, data, translate) for lang in ("en", "ar")}


# --------------------------------------------------------------------------- guided setup


def setup_hints(company):
	"""What the ledger shows about each question, in one sentence."""
	today = getdate()
	filters = frappe._dict(
		company=company, from_date=core.shift_months(today, -12), to_date=today, comparatives=0
	)
	ledger = Ledger(company, filters)
	facts = ledger.get_facts(get_periods(filters))
	currency = currency_of(company)
	money = lambda value: frappe.format_value(flt(value, 0), {"fieldtype": "Currency", "options": currency})
	total = lambda *lines: sum(f["amount"] for f in facts if f["original_line"] in lines)
	revenue = money(total("OP_REV"))
	return {
		"invests_in_financial_assets": _(
			"Last 12 months: {0} of investment income and {1} of revenue."
		).format(money(total("INV_CASH", "INV_INT", "INV_DIV", "INV_FV", "INV_ASSOC")), revenue),
		"invests_in_property": _("Last 12 months: {0} from investment property and {1} of revenue.").format(
			money(total("INV_PROP")), revenue
		),
		"provides_financing": _("Last 12 months: {0} of interest revenue and {1} of revenue.").format(
			money(total("OP_INT_REV")), revenue
		),
		"cost_view": _("Last 12 months: {0} of cost of sales.").format(
			money(-sum(f["amount"] for f in facts if f["function"] == "Cost of Sales" and f["amount"] < 0))
		),
		"can_trace_fx": _("Last 12 months: {0} vouchers with an unclear cause.").format(
			len(ledger.ambiguous_fx)
		),
		"zakat": _("Last 12 months: {0} of zakat.").format(money(-total("TAX_ZAKAT"))),
	}
