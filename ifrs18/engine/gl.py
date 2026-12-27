# Copyright (c) 2026, ifrs18 contributors
# License: GNU General Public License v3. See license.txt

"""Reads the ledger and the setup, and hands plain data to the pure engine. Never writes."""

from collections import defaultdict

import frappe
from erpnext.accounts.doctype.accounting_dimension.accounting_dimension import (
	get_accounting_dimensions,
	get_dimension_with_children,
)
from erpnext.accounts.report.financial_statements import get_cost_centers_with_children
from frappe import _
from frappe.desk.reportview import build_match_conditions
from frappe.query_builder.functions import Coalesce, Count, Sum
from frappe.utils import add_months, cint, cstr, flt, getdate, nowdate
from pypika.terms import LiteralValue

from ifrs18.engine import core
from ifrs18.engine.evidence import LEARNED_FIELDS

MAX_COMPARATIVES = 4
MAX_COLUMNS = 24
BATCH = 1000
FX_LINE_BY_CATEGORY = {"Operating": "OP_FX", "Investing": "INV_FX", "Financing": "FIN_FX"}
REVALUATION_TYPES = ("Exchange Rate Revaluation", "Exchange Gain Or Loss")


def check_company(company):
	if not company:
		frappe.throw(_("Select a company"))
	frappe.has_permission("Company", "read", doc=company, throw=True)


def get_catalog():
	lines = frappe.get_all("IFRS 18 Line Item", fields=["*"], order_by="sequence asc, code asc")
	if not lines:
		frappe.throw(_("IFRS 18 lines are missing. Run bench migrate."))
	return core.build_catalog(lines)


def get_profile(company):
	name = frappe.db.exists("IFRS 18 Company Profile", company)
	values = frappe.get_cached_doc("IFRS 18 Company Profile", name).as_dict() if name else {}
	profile = core.make_profile({k: values.get(k) for k in core.DEFAULT_PROFILE})
	profile["tax_rate"] = flt(values.get("tax_rate"))
	profile["first_application_date"] = values.get("first_application_date")
	profile["exists"] = bool(name)
	profile["evidence"] = values.get("activity_evidence")
	profile["answers"] = {row["question_code"]: row["answer"] for row in values.get("answers") or []}
	return profile


def get_accounts(company):
	accounts = frappe.get_all(
		"Account",
		filters={"company": company},
		fields=[
			"name",
			"account_name",
			"account_number",
			"root_type",
			"account_type",
			"parent_account",
			"is_group",
		],
		order_by="lft asc",
	)
	return {a.name: a for a in accounts}


def get_mappings(company, include_suggested=True):
	filters = {"company": company}
	if not include_suggested:
		filters["status"] = "Approved"
	return {
		m.account: m
		for m in frappe.get_all(
			"IFRS 18 Account Mapping",
			filters=filters,
			fields=[
				"account",
				"status",
				"approved_on",
				"line_item",
				"nature",
				"function",
				"ias1_caption",
				"cash_flow_line",
				"oci_line",
				"fx_category",
				"relates_to_customer_financing",
			],
			order_by="account asc",
		)
	}


def get_unapproved_accounts(company):
	"""Ledger accounts with postings that have no approved mapping of their own or from a parent."""
	accounts = get_accounts(company)
	approved = core.resolve_mappings(accounts, get_mappings(company, include_suggested=False))
	return [a for a in get_used_accounts(company) if a in accounts and a not in approved]


def get_used_accounts(company):
	gle = frappe.qb.DocType("GL Entry")
	rows = (
		frappe.qb.from_(gle)
		.select(gle.account)
		.distinct()
		.where((gle.company == company) & (gle.is_cancelled == 0))
		.run()
	)
	return sorted(row[0] for row in rows if row[0])


def get_learned_mappings(company, accounts):
	"""Approved mappings of every company this user can read, as evidence for new suggestions."""
	learned = frappe.get_list(
		"IFRS 18 Account Mapping",
		filters={"status": "Approved", "is_group": 0},
		fields=["account", "account_name", "root_type", *LEARNED_FIELDS],
		order_by="account asc",
		limit_page_length=0,
	)
	for mapping in learned:
		# groups of other companies are not comparable, so only the name counts there
		mapping.parent_account = (accounts.get(mapping.account) or {}).get("parent_account")
	return learned


def get_usage(company):
	"""How each account is used: entries by voucher, journal type and party type in the last two years."""
	gle, journal = frappe.qb.DocType("GL Entry"), frappe.qb.DocType("Journal Entry")
	rows = (
		frappe.qb.from_(gle)
		.left_join(journal)
		.on((gle.voucher_type == "Journal Entry") & (gle.voucher_no == journal.name))
		.select(
			gle.account,
			gle.voucher_type,
			gle.party_type,
			journal.voucher_type.as_("subtype"),
			Count(gle.name).as_("entries"),
		)
		.where((gle.company == company) & (gle.is_cancelled == 0))
		.where(gle.posting_date >= add_months(nowdate(), -24))
		.where(gle.voucher_type != "Period Closing Voucher")
		.groupby(gle.account, gle.voucher_type, gle.party_type, journal.voucher_type)
		.run(as_dict=True)
	)
	usage = defaultdict(list)
	for row in rows:
		usage[row.account].append(row)
	return usage


def get_usage_since_approval(company):
	"""Entries of each approved account, split into those made before and after the approval."""
	gle, mapping = frappe.qb.DocType("GL Entry"), frappe.qb.DocType("IFRS 18 Account Mapping")
	usage = defaultdict(lambda: ([], []))
	for index, condition in enumerate(
		(gle.creation <= mapping.approved_on, gle.creation > mapping.approved_on)
	):
		for row in (
			frappe.qb.from_(gle)
			.join(mapping)
			.on(gle.account == mapping.account)
			.select(gle.account, gle.voucher_type, gle.party_type, Count(gle.name).as_("entries"))
			.where((gle.company == company) & (gle.is_cancelled == 0) & (mapping.status == "Approved"))
			.where(gle.voucher_type != "Period Closing Voucher")
			.where(condition)
			.groupby(gle.account, gle.voucher_type, gle.party_type)
			.run(as_dict=True)
		):
			usage[row.account][index].append(row)
	return usage


def get_function_rules(company):
	rules = frappe.get_all(
		"IFRS 18 Function Rule",
		filters={"company": company, "disabled": 0},
		fields=["name", "account", "cost_center"],
		order_by="name asc",
	)
	if not rules:
		return []
	allocations = defaultdict(list)
	for row in frappe.get_all(
		"IFRS 18 Function Allocation",
		filters={"parent": ["in", [r.name for r in rules]], "parenttype": "IFRS 18 Function Rule"},
		fields=["parent", "function", "percentage"],
		order_by="parent asc, idx asc",
	):
		allocations[row.parent].append(row)
	return [{**rule, "allocations": allocations[rule.name]} for rule in rules]


def get_periods(filters):
	from_date, to_date = getdate(filters.get("from_date")), getdate(filters.get("to_date"))
	if not filters.get("from_date") or not filters.get("to_date"):
		frappe.throw(_("Select From Date and To Date"))
	if from_date > to_date:
		frappe.throw(_("From Date must be on or before To Date"))
	comparatives = min(max(cint(filters.get("comparatives")), 0), MAX_COMPARATIVES)
	periods = core.build_periods(
		from_date, to_date, filters.get("periodicity") or "Whole Period", comparatives
	)
	if len(periods) > MAX_COLUMNS:
		frappe.throw(
			_("This selection needs {0} columns. The limit is {1}.").format(len(periods), MAX_COLUMNS)
		)
	return periods


class Ledger:
	"""One company's ledger, seen through one reporting entity's profile."""

	def __init__(self, company, filters, catalog=None, profile=None):
		check_company(company)
		self.company = company
		self.filters = frappe._dict(filters or {})
		self.catalog = catalog or get_catalog()
		# a consolidated statement passes the group's profile, because main business activities are
		# judged for the reporting entity as a whole
		self.profile = profile or get_profile(company)
		self.accounts = get_accounts(company)
		self.include_suggested = cint(self.filters.get("include_suggested", 1))
		self.mappings = core.resolve_mappings(self.accounts, get_mappings(company, self.include_suggested))
		self.rules = get_function_rules(company)
		self.ambiguous_fx = []
		self.other_period_entries, self.undated_entries = set(), set()
		self._conditions = None

	# ----------------------------------------------------------------- queries

	def get_conditions(self, gle):
		"""Company, finance book, dimension and user permission conditions shared by every query."""
		if self._conditions is None:
			self._conditions = self.build_conditions(gle)
		return self._conditions

	def build_conditions(self, gle):
		conditions = (gle.company == self.company) & (gle.is_cancelled == 0)

		books = [cstr(self.filters.get("finance_book")), ""]
		default_book = frappe.get_cached_value("Company", self.company, "default_finance_book")
		if cint(self.filters.get("include_default_book_entries", 1)):
			if books[0] and default_book and books[0] != default_book:
				frappe.throw(_("To use a different finance book, uncheck 'Include Default Book Entries'"))
			books.append(cstr(default_book))
		conditions &= gle.finance_book.isin(sorted(set(books))) | gle.finance_book.isnull()

		if self.filters.get("cost_center"):
			conditions &= gle.cost_center.isin(
				get_cost_centers_with_children(self.filters.cost_center) or [""]
			)
		if self.filters.get("project"):
			conditions &= gle.project.isin(as_list(self.filters.project))
		for dimension in get_accounting_dimensions(as_list=False):
			value = self.filters.get(dimension.fieldname)
			if value:
				values = as_list(value)
				if frappe.get_cached_value("DocType", dimension.document_type, "is_tree"):
					values = get_dimension_with_children(dimension.document_type, values)
				conditions &= gle[dimension.fieldname].isin(values)

		# user permissions, exactly as in ERPNext's own financial statements
		if match := build_match_conditions("GL Entry"):
			conditions &= LiteralValue(f"({match})")
		return conditions

	def query(self, *fields):
		gle = frappe.qb.DocType("GL Entry")
		return gle, (
			frappe.qb.from_(gle)
			.select(*[gle[f] for f in fields], Sum(gle.debit - gle.credit).as_("amount"))
			.where(self.get_conditions(gle))
			.groupby(*[gle[f] for f in fields])
		)

	def movement_conditions(self, gle, period):
		# year-end closing only moves profit into equity, and opening entries are not movements
		return (
			(gle.posting_date >= period["from_date"])
			& (gle.posting_date <= period["to_date"])
			& (gle.voucher_type != "Period Closing Voucher")
			& ((gle.is_opening != "Yes") | gle.is_opening.isnull())
		)

	def get_movements(self, periods):
		rows = []
		for period in periods:
			gle, query = self.query("account", "cost_center")
			for row in query.where(self.movement_conditions(gle, period)).run(as_dict=True):
				if row.account in self.accounts:
					rows.append({**row, "amount": flt(row.amount), "key": period["key"]})
		return rows

	def get_balances(self, periods):
		rows = []
		for period in periods:
			gle, query = self.query("account")
			for row in query.where(gle.posting_date <= period["to_date"]).run(as_dict=True):
				if row.account in self.accounts:
					rows.append({**row, "amount": flt(row.amount), "key": period["key"]})
		return rows

	# ----------------------------------------------------------------- facts

	def is_profit_or_loss(self, account):
		return self.accounts[account].root_type in ("Income", "Expense")

	def get_facts(self, periods, movements=None):
		movements = self.get_movements(periods) if movements is None else movements
		rows = [r for r in movements if self.is_profit_or_loss(r["account"])]
		rows = self.trace_exchange_differences(rows, periods)
		facts = core.build_facts(
			rows, self.mappings, self.profile, self.catalog, self.rules, self.get_cost_center_parents()
		)
		if not self.has_dimension_filter():
			facts += core.reclassification_facts(
				self.get_reclassifications(periods), self.profile, self.catalog
			)
		return facts

	def has_dimension_filter(self):
		fields = ["cost_center", "project", *get_accounting_dimensions()]
		return any(self.filters.get(f) for f in fields)

	def get_cost_center_parents(self):
		if not self.rules:
			return {}
		return dict(
			frappe.get_all(
				"Cost Center",
				filters={"company": self.company},
				fields=["name", "parent_cost_center"],
				as_list=True,
				order_by="lft asc",
			)
		)

	def get_reclassifications(self, periods):
		parent = frappe.qb.DocType("IFRS 18 Reclassification")
		child = frappe.qb.DocType("IFRS 18 Reclassification Item")
		rows = (
			frappe.qb.from_(parent)
			.join(child)
			.on(child.parent == parent.name)
			.select(
				parent.name.as_("reference"),
				parent.from_date,
				parent.posting_date,
				child.from_line,
				child.to_line,
				child.amount,
				child.nature,
			)
			.where((parent.company == self.company) & (parent.docstatus == 1))
			.where(Coalesce(parent.from_date, parent.posting_date) <= max(p["to_date"] for p in periods))
			.where(parent.posting_date >= min(p["from_date"] for p in periods))
			.run(as_dict=True)
		)
		result = []
		for row in rows:
			dates = (getdate(row.from_date) if row.from_date else None, getdate(row.posting_date))
			matching = [p for p in periods if core.entry_applies(*dates, p)]
			result += [{**row, "key": period["key"]} for period in matching]
			if not matching and any(core.entry_overlaps(*dates, p) for p in periods):
				self.other_period_entries.add(row.reference)
			is_position = self.catalog[row.from_line]["statement"] == "Financial Position"
			if matching and is_position and not row.from_date:
				self.undated_entries.add(row.reference)
		return result

	# ----------------------------------------------------------------- exchange differences

	def get_fx_line(self, account):
		"""Category of exchange differences on a balance sheet account."""
		mapping = self.mappings.get(account) or {}
		if mapping.get("fx_category"):
			return FX_LINE_BY_CATEGORY[mapping["fx_category"]]
		return (self.catalog.get(mapping.get("line_item")) or {}).get("fx_line") or None

	def trace_exchange_differences(self, rows, periods):
		fx_accounts = {
			account
			for account, mapping in self.mappings.items()
			# an account mapped straight to an investing or financing line keeps that line
			if mapping["line_item"] == "OP_FX" and self.is_profit_or_loss(account)
		}
		if self.profile["fx_policy"] != "Trace to Source" or not any(
			r["account"] in fx_accounts for r in rows
		):
			return rows

		traced = [r for r in rows if r["account"] not in fx_accounts]
		legs = []
		for period in periods:
			gle, query = self.query("account", "cost_center", "voucher_type", "voucher_no")
			query = query.where(self.movement_conditions(gle, period)).where(
				gle.account.isin(sorted(fx_accounts))
			)
			legs += [{**row, "key": period["key"]} for row in query.run(as_dict=True)]

		shares = self.get_voucher_shares({(r["voucher_type"], r["voucher_no"]) for r in legs}, fx_accounts)
		for leg in legs:
			parts = shares[(leg["voucher_type"], leg["voucher_no"])]
			for line, share in parts.items():
				traced.append(
					{
						"account": leg["account"],
						"cost_center": leg["cost_center"],
						"key": leg["key"],
						"amount": flt(leg["amount"]) * share,
						"fx_line": line,
					}
				)
		return traced

	def get_voucher_shares(self, vouchers, fx_accounts):
		gle = frappe.qb.DocType("GL Entry")
		names = sorted({name for _type, name in vouchers})
		entries, revaluations = defaultdict(list), set()
		for start in range(0, len(names), BATCH):
			batch = names[start : start + BATCH]
			# every leg is needed to find the cause, so dimension filters do not apply here
			for row in (
				frappe.qb.from_(gle)
				.select(gle.voucher_type, gle.voucher_no, gle.account, (gle.debit - gle.credit).as_("amount"))
				.where((gle.company == self.company) & (gle.is_cancelled == 0) & gle.voucher_no.isin(batch))
				.run(as_dict=True)
			):
				entries[(row.voucher_type, row.voucher_no)].append(row)
			revaluations.update(
				frappe.get_all(
					"Journal Entry",
					filters={"name": ["in", batch], "voucher_type": ["in", REVALUATION_TYPES]},
					pluck="name",
					order_by="name asc",
				)
			)

		fx_line_by_account = {
			account: self.get_fx_line(account)
			for account in self.accounts
			if not self.is_profit_or_loss(account)
		}
		result = {}
		for voucher in sorted(vouchers):
			is_revaluation = voucher[0] == "Journal Entry" and voucher[1] in revaluations
			result[voucher], ambiguous = core.attribute_fx(
				entries[voucher], fx_accounts, fx_line_by_account, is_revaluation
			)
			if ambiguous:
				self.ambiguous_fx.append(voucher)
		return result


def as_list(value):
	if isinstance(value, str) and value.startswith("["):
		value = frappe.parse_json(value)
	return value if isinstance(value, list | tuple) else [value]
