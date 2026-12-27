# Copyright (c) 2026, ifrs18 contributors
# License: GNU General Public License v3. See license.txt

"""Whitelisted methods. Each one checks permissions before it does anything."""

import io

import frappe
from frappe import _
from frappe.utils import cint, flt, formatdate, get_first_day, getdate, now_datetime, nowdate

from ifrs18.engine import advisor, core, intercompany
from ifrs18.engine.gl import (
	check_company,
	get_accounts,
	get_learned_mappings,
	get_profile,
	get_unapproved_accounts,
	get_usage,
	get_used_accounts,
)
from ifrs18.engine.reports import run

MAPPING = "IFRS 18 Account Mapping"
PROFILE = "IFRS 18 Company Profile"
ELIMINATION = "IFRS 18 Elimination"
NOTE = "IFRS 18 Note"
SHEET_NAMES = {
	"IFRS 18 Statement of Profit or Loss": "Profit or Loss",
	"IFRS 18 Statement of Comprehensive Income": "Comprehensive Income",
	"IFRS 18 Statement of Financial Position": "Financial Position",
	"IFRS 18 Statement of Cash Flows": "Cash Flows",
	"IFRS 18 Statement of Changes in Equity": "Changes in Equity",
	"IFRS 18 Operating Expenses by Nature": "Expenses by Nature",
	"IFRS 18 Performance Measure Reconciliation": "Performance Measures",
	"IFRS 18 Transition Reconciliation": "Transition",
	"IFRS 18 Readiness and Exceptions": "Readiness",
	"IFRS 18 Compliance Check": "Compliance",
	"IFRS 18 Unusual Movements": "Movements",
}


def check_app_permission():
	"""Decides who sees the app on the apps screen."""
	if frappe.session.user == "Administrator":
		return True
	allowed = {"System Manager", "IFRS 18 Manager", "IFRS 18 Reviewer", "Accounts Manager", "Auditor"}
	return bool(allowed & set(frappe.get_roles()))


@frappe.whitelist(methods=["POST"])
def suggest_mappings(company: str, refresh: bool | int | str = False) -> dict:
	"""Draft a mapping for every ledger account that has none. Approved mappings are never touched."""
	from ifrs18.compat import has_account_category
	from ifrs18.engine.evidence import build_memory, improve
	from ifrs18.engine.suggest import suggest

	check_company(company)
	frappe.has_permission(MAPPING, "create", throw=True)

	accounts = get_accounts(company)
	memory, usage = build_memory(get_learned_mappings(company, accounts)), get_usage(company)
	categories = {}
	if has_account_category():
		categories = dict(
			frappe.get_all(
				"Account",
				filters={"company": company, "account_category": ["is", "set"]},
				fields=["name", "account_category"],
				as_list=True,
				order_by="name asc",
			)
		)
	existing = {
		m.account: m
		for m in frappe.get_all(
			MAPPING,
			filters={"company": company},
			fields=["name", "account", "status"],
			order_by="account asc",
		)
	}
	approved = core.resolve_mappings(
		accounts, {a: {"line_item": "x"} for a, m in existing.items() if m.status == "Approved"}
	)
	created = updated = 0
	for name, account in accounts.items():
		if account.is_group or name in approved:
			continue
		if name in existing and not cint(refresh):
			continue
		parents, current = [], account.parent_account
		while current in accounts:
			parents.append(accounts[current].account_name)
			current = accounts[current].parent_account
		details = {**account, "account_category": categories.get(name)}
		draft = improve(suggest(details, parents), details, parents, memory, usage.get(name) or ())
		if name in existing:
			doc = frappe.get_doc(MAPPING, existing[name].name)
			updated += 1
		else:
			doc = frappe.new_doc(MAPPING)
			doc.company, doc.account = company, name
			created += 1
		for field in (
			"line_item",
			"nature",
			"function",
			"cash_flow_line",
			"oci_line",
			"confidence",
			"reason",
		):
			doc.set(field, draft.get(field))
		doc.status = "Suggested"
		doc.save()
	return {"created": created, "updated": updated, "kept": len(approved)}


@frappe.whitelist(methods=["POST"])
def approve_mappings(names: str | list) -> int:
	"""Approve several mappings. The document itself checks that the user is a reviewer."""
	names = frappe.parse_json(names)
	if len(names) > 500:
		frappe.throw(_("Approve at most 500 mappings at a time"))
	approved = 0
	for name in names:
		doc = frappe.get_doc(MAPPING, name)
		doc.check_permission("write")
		if doc.status != "Approved":
			doc.status = "Approved"
			doc.save()
			approved += 1
	return approved


# --------------------------------------------------------------------------- guided setup


@frappe.whitelist()
def get_setup_questions(company: str) -> dict:
	"""Questions for the guided setup, with earlier answers and what the ledger shows."""
	from ifrs18.engine.review import setup_hints

	check_company(company)
	frappe.has_permission(PROFILE, "read", throw=True)
	hints = setup_hints(company) if frappe.has_permission("GL Entry", "report") else {}
	profile = get_profile(company)
	return {
		"questions": [
			{
				"code": q["code"],
				"label": _(q["question"]),
				"options": [{"value": o, "label": _(o)} for o in q["options"]],
				"parent": q.get("parent"),
				"paragraph": q["paragraph"],
				"hint": hints.get(q["code"]),
				"answer": profile["answers"].get(q["code"]),
			}
			for q in advisor.QUESTIONS
		],
		"evidence": profile["evidence"],
		"tax_rate": profile["tax_rate"] if profile["exists"] else 20,
		"first_application_date": profile["first_application_date"] or str(advisor.MANDATORY_FROM),
	}


def parse_answers(answers):
	answers = {k: v for k, v in frappe.parse_json(answers).items() if k in advisor.BY_CODE and v}
	try:
		return answers, advisor.recommend(answers)
	except ValueError as error:
		frappe.throw(_("Answer this question: {0}").format(_(advisor.BY_CODE[str(error)]["question"])))


@frappe.whitelist()
def preview_setup(company: str, answers: str | dict) -> list:
	"""Recommended policies for the answers. Saves nothing."""
	check_company(company)
	frappe.has_permission(PROFILE, "read", throw=True)
	profile, meta = get_profile(company), frappe.get_meta(PROFILE)
	result = []
	for row in parse_answers(answers)[1]:
		field = meta.get_field(row["field"]) if row["field"] else None
		text = lambda value, field=field: (
			(_("Yes") if cint(value) else _("No")) if field.fieldtype == "Check" else _(value)
		)
		result.append(
			{
				"setting": _(field.label) if field else _("Performance Measures"),
				"value": text(row["value"]) if field else "",
				"current": text(profile[row["field"]]) if field and profile["exists"] else "",
				"reason": _(advisor.REASONS[row["reason"]]),
				"paragraph": row["paragraph"],
			}
		)
	return result


@frappe.whitelist(methods=["POST"])
def apply_setup(
	company: str,
	answers: str | dict,
	evidence: str | None = None,
	first_application_date: str | None = None,
	tax_rate: float | int | str | None = None,
) -> str:
	"""Save the recommended policies and the answers behind them on the company profile."""
	check_company(company)
	answers, recommendations = parse_answers(answers)
	if frappe.db.exists(PROFILE, company):
		doc = frappe.get_doc(PROFILE, company)
		doc.check_permission("write")
	else:
		doc = frappe.new_doc(PROFILE)
		doc.company = company
		doc.check_permission("create")
	doc.update({r["field"]: r["value"] for r in recommendations if r["field"]})
	if evidence is not None:
		doc.activity_evidence = evidence
	if first_application_date:
		doc.first_application_date = first_application_date
	if tax_rate not in (None, ""):
		doc.tax_rate = flt(tax_rate)
	doc.set("answers", [])
	for row in recommendations:
		doc.append(
			"answers",
			{
				"question_code": row["code"],
				"question": _(advisor.BY_CODE[row["code"]]["question"]),
				"answer": row["answer"],
				"effect": _(advisor.REASONS[row["reason"]]),
				"paragraph": row["paragraph"],
			},
		)
	doc.assessed_by, doc.assessed_on = frappe.session.user, now_datetime()
	doc.save()
	return doc.name


# --------------------------------------------------------------------------- drafts


@frappe.whitelist(methods=["POST"])
def draft_eliminations(company: str, from_date: str, to_date: str, finance_book: str | None = None) -> dict:
	"""Draft the elimination of matched transactions. Nothing is submitted.

	A draft made earlier for the same period is replaced. A submitted one is never touched.
	"""
	from ifrs18.engine.review import get_pairs

	check_company(company)
	check_report_permission("IFRS 18 Intercompany Matching")
	frappe.has_permission(ELIMINATION, "create", throw=True)
	filters = frappe._dict(company=company, from_date=from_date, to_date=to_date, finance_book=finance_book)
	pairs = get_pairs(filters)[0]
	created, kept = [], []
	for kind in (intercompany.RESULT, intercompany.BALANCE):
		rows = intercompany.draft_rows(pairs, kind)
		existing = [
			row
			for row in frappe.get_all(
				ELIMINATION,
				filters={
					"company": company,
					"source": kind,
					"docstatus": ["<", 2],
					"posting_date": ["between", [from_date, to_date]],
				},
				fields=["name", "docstatus", "from_date", "posting_date"],
				order_by="docstatus desc, name asc",
			)
			# entries of version 1.1.1 and earlier have no period start
			if not row.from_date
			or (getdate(row.from_date), getdate(row.posting_date)) == (getdate(from_date), getdate(to_date))
		]
		if existing and existing[0].docstatus == 1:
			kept.append(existing[0].name)
			continue
		if not rows:
			continue
		doc = frappe.get_doc(ELIMINATION, existing[0].name) if existing else frappe.new_doc(ELIMINATION)
		doc.update(
			{
				"company": company,
				"source": kind,
				"from_date": from_date,
				"posting_date": to_date,
				"title": f"{_('Intercompany')}: {_(kind)}",
				"reason": _(
					"Drafted from transactions that both companies recorded between {0} and {1}. Review it before you submit."
				).format(formatdate(from_date), formatdate(to_date)),
			}
		)
		doc.set("items", rows)
		doc.save()
		created.append(doc.name)
	return {
		"created": created,
		"kept": kept,
		"unmatched": sum(p["status"] != intercompany.MATCHED for p in pairs),
	}


@frappe.whitelist(methods=["POST"])
def draft_notes(company: str, from_date: str, to_date: str) -> dict:
	"""Write a draft of every note the company needs. Existing notes are kept."""
	from ifrs18.engine.review import note_figures, write_note

	check_company(company)
	check_report_permission("IFRS 18 Compliance Check")
	frappe.has_permission(NOTE, "create", throw=True)
	needed, data = note_figures(company, from_date, to_date)
	created = []
	for note_type in needed:
		key = {"company": company, "note_type": note_type, "from_date": from_date, "to_date": to_date}
		if frappe.db.exists(NOTE, {**key, "docstatus": ["<", 2]}):
			continue
		text = write_note(note_type, data)
		doc = frappe.get_doc({"doctype": NOTE, **key, "text_en": text["en"], "text_ar": text["ar"]})
		doc.insert()
		created.append(doc.name)
	return {"created": created, "kept": len(needed) - len(created)}


def can_open_report(report):
	doc = frappe.get_cached_doc("Report", report)
	return bool(doc.is_permitted() and frappe.has_permission(doc.ref_doctype, "report"))


def check_report_permission(report):
	if not can_open_report(report):
		frappe.throw(_("You do not have access to {0}").format(_(report)), frappe.PermissionError)


@frappe.whitelist()
def export_pack(
	company: str, from_date: str, to_date: str, comparatives: int | str = 1, finance_book: str | None = None
):
	"""Download every single-company statement and note as one Excel workbook."""
	from openpyxl import Workbook
	from openpyxl.styles import Font
	from openpyxl.utils import get_column_letter

	check_company(company)
	for report in SHEET_NAMES:
		check_report_permission(report)
	if not frappe.has_permission("GL Entry", "export"):
		frappe.throw(_("You are not allowed to export ledger data"), frappe.PermissionError)

	workbook = Workbook()
	workbook.remove(workbook.active)
	for report, title in SHEET_NAMES.items():
		result = run(
			report,
			{
				"company": company,
				"from_date": from_date,
				"to_date": to_date,
				"comparatives": cint(comparatives),
				"finance_book": finance_book,
			},
		)
		sheet = workbook.create_sheet(title=title)
		sheet.sheet_view.rightToLeft = (frappe.local.lang or "").startswith("ar")
		sheet.append([excel_text(company)])
		sheet.append([excel_text(_(report))])
		sheet.append([f"{from_date} - {to_date}"])
		sheet.append([])
		sheet.append([excel_text(c["label"]) for c in result["columns"]])
		for row in (1, 2, 5):
			for cell in sheet[row]:
				cell.font = Font(bold=True)
		for row in result["data"]:
			values = []
			for column in result["columns"]:
				value = row.get(column["fieldname"])
				is_number = column["fieldtype"] == "Currency"
				values.append(
					(flt(value, 2) if value is not None else None) if is_number else excel_text(value)
				)
			if values and isinstance(values[0], str):
				values[0] = "    " * cint(row.get("indent")) + values[0]
			sheet.append(values)
			for cell, column in zip(sheet[sheet.max_row], result["columns"], strict=True):
				if column["fieldtype"] == "Currency":
					cell.number_format = "#,##0.00;(#,##0.00);-"
				if row.get("bold"):
					cell.font = Font(bold=True)
		for index, column in enumerate(result["columns"], 1):
			sheet.column_dimensions[get_column_letter(index)].width = max(12, column.get("width", 120) / 8)
		sheet.freeze_panes = "B6"

	output = io.BytesIO()
	workbook.save(output)
	frappe.response["filename"] = f"IFRS 18 - {company} - {to_date}.xlsx"
	frappe.response["filecontent"] = output.getvalue()
	frappe.response["type"] = "binary"


def excel_text(value):
	"""Stop text from the database being read as a formula by a spreadsheet program."""
	from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

	text = "" if value is None else ILLEGAL_CHARACTERS_RE.sub("", str(value))
	return f"'{text}" if text[:1] in ("=", "+", "-", "@") else text


# --------------------------------------------------------------------------- number cards


def _card_company(report):
	"""The user's company, or nothing when the user cannot open the report behind the card."""
	if not can_open_report(report):
		return None
	company = frappe.defaults.get_user_default("Company")
	return company if company and frappe.has_permission("Company", "read", doc=company) else None


@frappe.whitelist()
def card_operating_profit(filters: str | dict | None = None) -> dict:
	company = _card_company("IFRS 18 Statement of Profit or Loss")
	if not company:
		return {"value": None, "fieldtype": "Currency"}
	today = getdate(nowdate())
	years = frappe.get_all(
		"Fiscal Year",
		filters={"disabled": 0, "year_start_date": ["<=", today], "year_end_date": [">=", today]},
		pluck="year_start_date",
		order_by="year_start_date desc",
		limit=1,
	)
	start = years[0] if years else get_first_day(today)
	args = {
		"company": company,
		"from_date": str(start),
		"to_date": str(today),
		"comparatives": 0,
		"show_accounts": 0,
	}
	data = run("IFRS 18 Statement of Profit or Loss", args)["data"]
	row = next(r for r in data if r["code"] == "OPERATING_PROFIT")
	value = next((v for k, v in row.items() if k.startswith("p2")), 0)
	return {
		"value": value,
		"fieldtype": "Currency",
		"route": ["query-report", "IFRS 18 Statement of Profit or Loss"],
		"route_options": {"company": company},
	}


@frappe.whitelist()
def card_accounts_to_review(filters: str | dict | None = None) -> dict:
	company = _card_company("IFRS 18 Readiness and Exceptions")
	return {
		"value": len(get_unapproved_accounts(company)) if company else None,
		"fieldtype": "Int",
		"route": ["query-report", "IFRS 18 Readiness and Exceptions"],
		"route_options": {"company": company},
	}


@frappe.whitelist()
def card_mapping_coverage(filters: str | dict | None = None) -> dict:
	company = _card_company("IFRS 18 Readiness and Exceptions")
	if not company:
		return {"value": None, "fieldtype": "Percent"}
	used = len(get_used_accounts(company))
	pending = len(get_unapproved_accounts(company))
	return {
		"value": round(100 * (used - pending) / used, 1) if used else 0,
		"fieldtype": "Percent",
		"route": ["List", MAPPING],
		"route_options": {"company": company},
	}
