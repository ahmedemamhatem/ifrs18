# Copyright (c) 2026, ifrs18 contributors
# License: GNU General Public License v3. See license.txt

"""Group eliminations. Pure Python, no Frappe.

An elimination is a balanced worksheet entry on statement lines. Company columns, eliminations and the
group total are ordinary keys, so the single-company statement builders are reused unchanged.
"""

from ifrs18.engine.position import ASSETS

ELIMINATIONS = "eliminations"
GROUP = "group_total"


def is_balanced(rows, tolerance=0.005):
	return abs(sum(float(r.get("debit") or 0) - float(r.get("credit") or 0) for r in rows)) < tolerance


def elimination_facts(entries, catalog):
	"""Profit or loss effect: a credit increases profit."""
	facts = []
	for entry in entries:
		for row in entry["rows"]:
			line = catalog[row["line_item"]]
			if line["statement"] != "Profit or Loss":
				continue
			facts.append(
				{
					"key": ELIMINATIONS,
					"account": None,
					"reference": entry["name"],
					"original_line": line["code"],
					"line": line["code"],
					"category": line["category"],
					"nature": line.get("nature"),
					"function": line.get("function"),
					"ias1_caption": line.get("ias1_caption"),
					"cash_flow_line": None,
					"amount": float(row.get("credit") or 0) - float(row.get("debit") or 0),
				}
			)
	return facts


def elimination_balance_records(entries, catalog):
	"""Balance sheet effect. The entry's own profit effect goes to the unclosed result."""
	records = []
	for entry in entries:
		for row in entry["rows"]:
			line = catalog[row["line_item"]]
			net_debit = float(row.get("debit") or 0) - float(row.get("credit") or 0)
			if line["statement"] == "Profit or Loss":
				code, amount = "EQ_PROFIT", -net_debit
			elif line["statement"] == "Financial Position":
				code = line["code"]
				amount = net_debit if line["category"] in ASSETS else -net_debit
			else:
				continue
			records.append(
				{
					"key": ELIMINATIONS,
					"line": code,
					"account": None,
					"reference": entry["name"],
					"amount": amount,
				}
			)
	return records


def with_group_total(records):
	"""Copy every record into the group column, so totals are the sum of all other columns."""
	return [*records, *({**record, "key": GROUP} for record in records)]
