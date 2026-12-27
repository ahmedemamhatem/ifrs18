# Copyright (c) 2026, ifrs18 contributors
# License: GNU General Public License v3. See license.txt

"""Statement of financial position and statement of changes in equity. Pure Python, no Frappe."""

from ifrs18.engine.core import UNMAPPED_BALANCE_LINE, _row, line_rows, sum_values

ASSETS = ("Non-current Assets", "Current Assets")
LIABILITIES = ("Non-current Liabilities", "Current Liabilities")


def balance_line(account, mapping, catalog):
	code = (mapping or {}).get("line_item")
	if code and code in catalog and catalog[code]["statement"] == "Financial Position":
		return code
	return UNMAPPED_BALANCE_LINE.get(account.get("root_type"), "BS_UNM_A")


def balance_records(rows, accounts, mappings, catalog):
	"""Closing balances by line. Assets are positive debits; equity and liabilities positive credits.

	Profit or loss accounts that still hold a balance have not been closed yet, so their total is shown
	as a separate equity line. This is what keeps the statement balanced before year-end closing.
	"""
	records = []
	for row in rows:
		account = accounts[row["account"]]
		if account["root_type"] in ("Income", "Expense"):
			line, sign, name = "EQ_PROFIT", -1, None
		else:
			line = balance_line(account, mappings.get(row["account"]), catalog)
			sign, name = (1 if catalog[line]["category"] in ASSETS else -1), row["account"]
		records.append(
			{
				"key": row["key"],
				"line": line,
				"account": name,
				"reference": None if name else "Income and expense accounts",
				"amount": sign * float(row["amount"] or 0),
			}
		)
	return records


def reclassification_records(entries, catalog):
	"""Move an amount between two balance lines without changing the balance check."""
	records = []
	for entry in entries:
		source, target = catalog[entry["from_line"]], catalog[entry["to_line"]]
		if source["statement"] != "Financial Position":
			continue
		same_side = (source["category"] in ASSETS) == (target["category"] in ASSETS)
		amount = float(entry["amount"])
		for code, sign in ((entry["from_line"], -1), (entry["to_line"], 1 if same_side else -1)):
			records.append(
				{
					"key": entry["key"],
					"line": code,
					"account": None,
					"reference": entry.get("reference"),
					"amount": sign * amount,
				}
			)
	return records


def statement_of_financial_position(records, keys, catalog, **options):
	rows, totals = [], {}

	def section(category):
		codes = [
			c
			for c, line in catalog.items()
			if line["statement"] == "Financial Position" and line["category"] == category
		]
		totals[category] = sum_values(
			({r["key"]: r["amount"]} for r in records if catalog[r["line"]]["category"] == category), keys
		)
		lines = line_rows(records, codes, keys, catalog, **options)
		if lines:
			rows.append(_row("category", category, category, None, 0, bold=True))
			rows.extend(lines)
			rows.append(
				_row("subtotal", f"TOTAL_{category}", f"Total: {category}", totals[category], 0, bold=True)
			)

	def total(code, label, parts):
		totals[code] = sum_values([totals[p] for p in parts], keys)
		rows.append(_row("subtotal", code, label, totals[code], 0, bold=True))

	for category in ASSETS:
		section(category)
	total("TOTAL_ASSETS", "Total assets", ASSETS)
	section("Equity")
	for category in LIABILITIES:
		section(category)
	total("TOTAL_LIABILITIES", "Total liabilities", LIABILITIES)
	total("TOTAL_EQUITY_LIABILITIES", "Total equity and liabilities", ("Equity", "TOTAL_LIABILITIES"))
	totals["DIFFERENCE"] = {
		key: totals["TOTAL_ASSETS"][key] - totals["TOTAL_EQUITY_LIABILITIES"][key] for key in keys
	}
	return rows, totals


def oci_records(movements, accounts, mappings, catalog):
	records = []
	for row in movements:
		if accounts[row["account"]]["root_type"] != "Equity":
			continue
		line = (mappings.get(row["account"]) or {}).get("oci_line")
		if line and line in catalog:
			records.append(
				{
					"key": row["key"],
					"line": line,
					"account": row["account"],
					"amount": -float(row["amount"] or 0),
				}
			)
	return records


def statement_of_changes_in_equity(
	closing, movements, profit, accounts, mappings, catalog, key, reclassifications=()
):
	"""Return ``(components, rows)`` for one period.

	The current result is shown inside retained earnings, whether or not it has been closed. Opening
	balances are derived as closing less movement, so entries flagged as opening count as opening.
	"""
	merge = lambda code: "EQ_RE" if code == "EQ_PROFIT" else code
	closing_by_line, oci_by_line, other_by_line = {}, {}, {}

	def add(target, code, amount):
		target[merge(code)] = target.get(merge(code), 0.0) + amount

	for record in closing:
		if record["key"] == key and catalog[record["line"]]["category"] == "Equity":
			add(closing_by_line, record["line"], record["amount"])
	for row in movements:
		account = accounts[row["account"]]
		if row["key"] != key or account["root_type"] in ("Income", "Expense"):
			continue
		mapping = mappings.get(row["account"]) or {}
		code = balance_line(account, mapping, catalog)
		if catalog[code]["category"] == "Equity":
			is_oci = account["root_type"] == "Equity" and mapping.get("oci_line") in catalog
			add(oci_by_line if is_oci else other_by_line, code, -float(row["amount"] or 0))

	for record in reclassifications:
		if record["key"] == key and catalog[record["line"]]["category"] == "Equity":
			add(closing_by_line, record["line"], record["amount"])
			add(other_by_line, record["line"], record["amount"])

	used = set(closing_by_line) | set(oci_by_line) | set(other_by_line) | {"EQ_RE"}
	components = [c for c in catalog if c in used]
	profit_by_line = {"EQ_RE": profit}
	opening = {
		c: closing_by_line.get(c, 0.0)
		- profit_by_line.get(c, 0.0)
		- oci_by_line.get(c, 0.0)
		- other_by_line.get(c, 0.0)
		for c in components
	}
	rows = []
	for code, label, values, bold in (
		("OPENING", "Opening balance", opening, True),
		("PROFIT", "Profit or loss", profit_by_line, False),
		("OCI", "Other comprehensive income", oci_by_line, False),
		("OWNERS", "Transactions with owners and other changes", other_by_line, False),
		("CLOSING", "Closing balance", closing_by_line, True),
	):
		values = {c: values.get(c, 0.0) for c in components}
		rows.append(
			{"code": code, "label": label, "values": values, "total": sum(values.values()), "bold": bold}
		)
	return components, rows
