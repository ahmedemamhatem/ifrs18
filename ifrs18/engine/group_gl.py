# Copyright (c) 2026, ifrs18 contributors
# License: GNU General Public License v3. See license.txt

"""Reads what group companies recorded with each other. Never writes."""

from collections import defaultdict

import frappe
from frappe.query_builder.functions import Sum
from frappe.utils import flt

from ifrs18.engine import core, position
from ifrs18.engine.intercompany import BALANCE, RESULT

INVOICES, JOURNALS = "Invoices", "Journals"


def get_sides(ledgers, period):
	"""Return ``(sides, in_assets)``.

	``in_assets`` is the amount bought within the group that went to inventory or other assets. Part of the
	seller's profit may still be inside it, which only a person can work out.
	"""
	names = [ledger.company for ledger in ledgers]
	sides, in_assets = [], 0.0
	for ledger in ledgers:
		for doctype in ("Sales Invoice", "Purchase Invoice"):
			found, assets = invoice_sides(ledger, names, period, doctype)
			sides += found
			in_assets += assets
		sides += party_sides(ledger, names, period)
		sides += journal_sides(ledger, names, period)
	return sides, in_assets


def _result_lines(ledger, rows):
	"""Turn profit or loss rows into ``(line, debit minus credit)`` on the lines the statement uses."""
	facts = core.build_facts(
		[{**row, "key": "k"} for row in rows],
		ledger.mappings,
		ledger.profile,
		ledger.catalog,
		ledger.rules,
		ledger.get_cost_center_parents(),
	)
	return [(fact["line"], -fact["amount"]) for fact in facts]


def invoice_sides(ledger, companies, period, doctype):
	"""Net invoice amounts without tax, by partner."""
	is_sale = doctype == "Sales Invoice"
	parent, item = frappe.qb.DocType(doctype), frappe.qb.DocType(f"{doctype} Item")
	account = item.income_account if is_sale else item.expense_account
	rows = (
		frappe.qb.from_(parent)
		.join(item)
		.on(item.parent == parent.name)
		.select(
			parent.represents_company.as_("partner"),
			account.as_("account"),
			item.cost_center,
			Sum(item.base_net_amount).as_("amount"),
		)
		.where((parent.docstatus == 1) & (parent.company == ledger.company))
		.where(parent.represents_company.isin(companies) & (parent.represents_company != ledger.company))
		.where((parent.posting_date >= period["from_date"]) & (parent.posting_date <= period["to_date"]))
		.where((parent.is_opening != "Yes") | parent.is_opening.isnull())
		.groupby(parent.represents_company, account, item.cost_center)
		.run(as_dict=True)
	)
	sides, in_assets = [], 0.0
	by_partner = defaultdict(list)
	for row in rows:
		by_partner[row.partner].append({**row, "amount": flt(row.amount) * (-1 if is_sale else 1)})
	for partner, partner_rows in sorted(by_partner.items()):
		result = [r for r in partner_rows if is_result(ledger, r["account"])]
		stock = sum(r["amount"] for r in partner_rows if r not in result)
		lines = _result_lines(ledger, result)
		if stock:
			# goods that went to stock or assets reach profit through the seller's cost of sales
			line = core.presented_expense_line(
				"OP_COS",
				"Raw Materials and Consumables",
				"Cost of Sales",
				ledger.profile["expense_presentation"],
				ledger.catalog,
			)
			lines.append((line, stock))
			in_assets += 0 if is_sale else stock
		seller, buyer = (ledger.company, partner) if is_sale else (partner, ledger.company)
		sides += [_side(RESULT, seller, buyer, ledger.company, INVOICES, *line) for line in lines]
	return sides, in_assets


def is_result(ledger, account):
	return account in ledger.accounts and ledger.is_profit_or_loss(account)


def _side(kind, seller, buyer, company, source, line, amount):
	return {
		"kind": kind,
		"seller": seller,
		"buyer": buyer,
		"company": company,
		"source": source,
		"line": line,
		"amount": amount,
	}


def get_internal_parties(companies):
	parties = {}
	for party_type, flag in (("Customer", "is_internal_customer"), ("Supplier", "is_internal_supplier")):
		for row in frappe.get_all(
			party_type,
			filters={flag: 1, "represents_company": ["in", companies]},
			fields=["name", "represents_company"],
			order_by="name asc",
		):
			parties[(party_type, row.name)] = row.represents_company
	return parties


def party_sides(ledger, companies, period):
	"""Balances with customers and suppliers that are companies of the group."""
	parties = get_internal_parties(companies)
	if not parties:
		return []
	gle, query = ledger.query("account", "party_type", "party")
	query = query.where(gle.posting_date <= period["to_date"]).where(
		gle.party.isin(sorted({name for _type, name in parties}))
	)
	sides = []
	for row in query.run(as_dict=True):
		partner = parties.get((row.party_type, row.party))
		if not partner or partner == ledger.company or row.account not in ledger.accounts:
			continue
		if ledger.is_profit_or_loss(row.account):
			continue
		line = position.balance_line(
			ledger.accounts[row.account], ledger.mappings.get(row.account), ledger.catalog
		)
		is_sale = row.party_type == "Customer"
		seller, buyer = (ledger.company, partner) if is_sale else (partner, ledger.company)
		sides.append(_side(BALANCE, seller, buyer, ledger.company, INVOICES, line, flt(row.amount)))
	return sides


def journal_sides(ledger, companies, period):
	"""Linked inter-company journals. Cash and external parties are not part of the mutual position."""
	gle, query = ledger.query("account", "cost_center")
	own = frappe.qb.DocType("Journal Entry").as_("own_journal")
	other = frappe.qb.DocType("Journal Entry").as_("other_journal")
	query = (
		query.join(own)
		.on((gle.voucher_type == "Journal Entry") & (gle.voucher_no == own.name))
		.join(other)
		.on(own.inter_company_journal_entry_reference == other.name)
		.select(other.company.as_("partner"))
		.where(own.voucher_type == "Inter Company Journal Entry")
		.where(other.company.isin(companies) & (other.company != ledger.company))
		.where((gle.party == "") | gle.party.isnull())
		.groupby(other.company)
	)
	sides = []
	for kind, condition in (
		(BALANCE, gle.posting_date <= period["to_date"]),
		(RESULT, ledger.movement_conditions(gle, period)),
	):
		results = defaultdict(list)
		for row in query.where(condition).run(as_dict=True):
			if row.account not in ledger.accounts:
				continue
			seller, buyer = sorted((ledger.company, row.partner))
			if ledger.is_profit_or_loss(row.account):
				if kind == RESULT:
					results[(seller, buyer)].append(row)
			elif kind == BALANCE:
				line = position.balance_line(
					ledger.accounts[row.account], ledger.mappings.get(row.account), ledger.catalog
				)
				if not ledger.catalog[line].get("is_cash"):
					sides.append(
						_side(BALANCE, seller, buyer, ledger.company, JOURNALS, line, flt(row.amount))
					)
		for (seller, buyer), rows in results.items():
			sides += [
				_side(RESULT, seller, buyer, ledger.company, JOURNALS, line, amount)
				for line, amount in _result_lines(ledger, rows)
			]
	return sides
