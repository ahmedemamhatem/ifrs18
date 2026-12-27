# Copyright (c) 2026, ifrs18 contributors
# License: GNU General Public License v3. See license.txt

"""Indirect statement of cash flows that starts from operating profit. Pure Python, no Frappe.

Every posting balances, so the movement in cash equals the opposite movement of all other accounts. The
statement assigns each of those movements to exactly one line. It can therefore never disagree with the
ledger's cash movement, whatever the mapping looks like. A poor mapping puts an amount on the wrong
line, but cannot lose it.
"""

from ifrs18.engine.core import FINANCING, INVESTING, OPERATING, _row, line_rows, resolve_line, sum_values
from ifrs18.engine.position import balance_line

# interest and dividend lines that a lender or investor may present in another section
FLOW_LINES = {
	"CF_INV_INTR": (
		"interest_received_category",
		{OPERATING: "CF_OP_INTR", INVESTING: "CF_INV_INTR", FINANCING: "CF_FIN_INTR"},
	),
	"CF_INV_DIVR": (
		"dividends_received_category",
		{OPERATING: "CF_OP_DIVR", INVESTING: "CF_INV_DIVR", FINANCING: "CF_FIN_DIVR"},
	),
	"CF_FIN_INTP": (
		"interest_paid_category",
		{OPERATING: "CF_OP_INTP", INVESTING: "CF_INV_INTP", FINANCING: "CF_FIN_INTP"},
	),
}
OPERATING_SECTIONS = ("Adjustments", "Working Capital", "Other Operating")

# non-cash natures: (line that adds the expense back, line that already holds the matching credit)
NON_CASH_NATURES = {
	"Depreciation": ("CF_ADJ_DA", "CF_INV_PPE"),
	"Amortisation": ("CF_ADJ_DA", "CF_INV_INTANG"),
	"Impairment of Non-financial Assets": ("CF_ADJ_IMP", "CF_INV_PPE"),
	"Inventory Write-downs": ("CF_ADJ_PROV", "CF_WC_INV"),
}


def has_specified_activity(profile):
	return any(
		profile[field]
		for field in ("invests_in_financial_assets", "invests_in_property", "provides_financing")
	)


def flow_category(field, profile, catalog):
	"""One single section for each of interest received, interest paid and dividends received."""
	default = FINANCING if field == "interest_paid_category" else INVESTING
	if not has_specified_activity(profile):
		return default
	if profile[field] != "Automatic":
		return profile[field]
	source = {
		"interest_received_category": "INV_INT",
		"dividends_received_category": "INV_DIV",
		"interest_paid_category": "FIN_BORR",
	}[field]
	# a lender's main interest income is its operating interest revenue
	if field == "interest_received_category" and profile["provides_financing"]:
		return OPERATING
	return catalog[resolve_line(source, profile, catalog)]["category"]


def route(code, profile, catalog):
	if code in FLOW_LINES:
		field, targets = FLOW_LINES[code]
		return targets[flow_category(field, profile, catalog)]
	return code


def section_of(code, catalog):
	category = catalog[code]["category"]
	return OPERATING if category in OPERATING_SECTIONS else category


def cash_flow_records(facts, movements, accounts, mappings, profile, catalog):
	"""Return ``(records, cash_accounts)``. Each record is one amount on one cash flow line."""
	records = []

	def add(key, line, amount, account=None, reference=None):
		records.append(
			{"key": key, "line": line, "amount": amount, "account": account, "reference": reference}
		)

	for fact in facts:
		amount, key = fact["amount"], fact["key"]
		detail = {"account": fact.get("account"), "reference": fact.get("reference")}
		original = catalog[fact["original_line"]]
		add_back, offset = NON_CASH_NATURES.get(fact["nature"], (None, None))
		target = fact.get("cash_flow_line") or original.get("cash_flow_line") or offset
		target = route(target, profile, catalog) if target else None

		if fact["category"] != OPERATING:
			add(key, target or "CF_OP_OTH", amount, **detail)
			continue

		add(key, "OPERATING_PROFIT", amount, **detail)
		adjustment = original.get("cash_flow_adjustment") or add_back
		if target and (adjustment or section_of(target, catalog) != OPERATING):
			add(key, adjustment or "CF_ADJ_OTH", -amount, **detail)
			add(key, target, amount, **detail)

	cash_accounts = set()
	for row in movements:
		account = accounts[row["account"]]
		if account["root_type"] in ("Income", "Expense"):
			continue
		mapping = mappings.get(row["account"]) or {}
		line = catalog[balance_line(account, mapping, catalog)]
		if line.get("is_cash"):
			cash_accounts.add(row["account"])
			continue
		target = (
			mapping.get("cash_flow_line")
			or (catalog.get(mapping.get("oci_line")) or {}).get("cash_flow_line")
			or line.get("cash_flow_line")
			or "CF_UNMAPPED"
		)
		add(row["key"], route(target, profile, catalog), -float(row["amount"] or 0), account=row["account"])
	return records, cash_accounts


def reclassification_records(entries, catalog):
	records = []
	for entry in entries:
		if catalog[entry["from_line"]]["statement"] != "Cash Flows":
			continue
		for code, sign in ((entry["from_line"], -1), (entry["to_line"], 1)):
			records.append(
				{
					"key": entry["key"],
					"line": code,
					"amount": sign * float(entry["amount"]),
					"account": None,
					"reference": entry.get("reference"),
				}
			)
	return records


def statement_of_cash_flows(records, opening_cash, closing_cash, keys, catalog, **options):
	rows, totals = [], {}

	def values_of(predicate):
		return sum_values(({r["key"]: r["amount"]} for r in records if predicate(r["line"])), keys)

	def lines(category):
		codes = [
			c
			for c, line in catalog.items()
			if line["statement"] == "Cash Flows" and line["category"] == category
		]
		return line_rows(records, codes, keys, catalog, **options)

	def subtotal(code, label, values):
		totals[code] = values
		rows.append(_row("subtotal", code, label, values, 0, bold=True))

	rows.append(_row("category", OPERATING, "Cash flows from operating activities", None, 0, bold=True))
	profit = values_of(lambda c: c == "OPERATING_PROFIT")
	totals["OPERATING_PROFIT"] = profit
	rows.append(_row("line", "OPERATING_PROFIT", "Operating profit or loss", profit, 1, is_line=True))
	for section, heading in (
		("Adjustments", "Adjustments for"),
		("Working Capital", "Changes in working capital"),
		("Other Operating", None),
	):
		section_rows = lines(section)
		if section_rows and heading:
			rows.append(_row("heading", section, heading, None, 1, italic=True))
		rows.extend(section_rows)
	operating = values_of(
		lambda c: c == "OPERATING_PROFIT" or (c in catalog and catalog[c]["category"] in OPERATING_SECTIONS)
	)
	subtotal("CFO", "Net cash from operating activities", operating)

	for category, heading, code, label in (
		(INVESTING, "Cash flows from investing activities", "CFI", "Net cash from investing activities"),
		(FINANCING, "Cash flows from financing activities", "CFF", "Net cash from financing activities"),
	):
		rows.append(_row("category", category, heading, None, 0, bold=True))
		rows.extend(lines(category))
		subtotal(
			code, label, values_of(lambda c, cat=category: c in catalog and catalog[c]["category"] == cat)
		)

	exchange = values_of(lambda c: c == "CF_FX_CASH")
	rows.extend(lines("Exchange Effect"))
	net = sum_values([totals["CFO"], totals["CFI"], totals["CFF"], exchange], keys)
	subtotal("NET_CHANGE", "Net increase or decrease in cash and cash equivalents", net)
	subtotal("OPENING_CASH", "Cash and cash equivalents at the beginning of the period", dict(opening_cash))
	subtotal("CLOSING_CASH", "Cash and cash equivalents at the end of the period", dict(closing_cash))
	totals["DIFFERENCE"] = {key: opening_cash[key] + net[key] - closing_cash[key] for key in keys}
	return rows, totals
