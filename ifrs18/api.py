# Copyright (c) 2026, ifrs18 contributors
# License: GNU General Public License v3. See license.txt

"""Whitelisted methods. Each one checks permissions before it does anything."""

import io

import frappe
from frappe import _
from frappe.utils import cint, flt, get_first_day, getdate, nowdate

from ifrs18.engine import core
from ifrs18.engine.gl import (
	check_company,
	get_accounts,
	get_unapproved_accounts,
	get_used_accounts,
)
from ifrs18.engine.reports import run

MAPPING = "IFRS 18 Account Mapping"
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
	from ifrs18.engine.suggest import suggest

	check_company(company)
	frappe.has_permission(MAPPING, "create", throw=True)

	accounts = get_accounts(company)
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
		draft = suggest({**account, "account_category": categories.get(name)}, parents)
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


def check_report_permission(report):
	doc = frappe.get_cached_doc("Report", report)
	if not doc.is_permitted() or not frappe.has_permission(doc.ref_doctype, "report"):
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
	text = "" if value is None else str(value)
	return f"'{text}" if text[:1] in ("=", "+", "-", "@") else text


# --------------------------------------------------------------------------- number cards


def _card_company():
	company = frappe.defaults.get_user_default("Company")
	return company if company and frappe.has_permission("Company", "read", doc=company) else None


@frappe.whitelist()
def card_operating_profit(filters: str | dict | None = None) -> dict:
	check_report_permission("IFRS 18 Statement of Profit or Loss")
	company = _card_company()
	if not company:
		return {"value": 0, "fieldtype": "Currency"}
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
	check_report_permission("IFRS 18 Readiness and Exceptions")
	company = _card_company()
	return {
		"value": len(get_unapproved_accounts(company)) if company else 0,
		"fieldtype": "Int",
		"route": ["query-report", "IFRS 18 Readiness and Exceptions"],
		"route_options": {"company": company},
	}


@frappe.whitelist()
def card_mapping_coverage(filters: str | dict | None = None) -> dict:
	check_report_permission("IFRS 18 Readiness and Exceptions")
	company = _card_company()
	used = len(get_used_accounts(company)) if company else 0
	pending = len(get_unapproved_accounts(company)) if company else 0
	return {
		"value": round(100 * (used - pending) / used, 1) if used else 0,
		"fieldtype": "Percent",
		"route": ["List", MAPPING],
		"route_options": {"company": company},
	}
