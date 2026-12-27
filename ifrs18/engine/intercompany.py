# Copyright (c) 2026, ifrs18 contributors
# License: GNU General Public License v3. See license.txt

"""Finds transactions between group companies and drafts their elimination. Pure Python, no Frappe.

A *side* is what one company recorded with another: ``{"kind", "seller", "buyer", "company", "source",
"line", "amount"}`` with ``amount`` as debit minus credit. The two companies of a pair record opposite
amounts, so their sum is the difference. Only the part that both recorded is eliminated, which means a
draft always balances and a difference is reported instead of hidden.
"""

from collections import defaultdict

RESULT = "Sales and Expenses"
BALANCE = "Balances"
MATCHED = "Matched"
DIFFERENT = "Different Amounts"
ONE_SIDED = "Only One Company Recorded It"
TOLERANCE = 0.05


def match(sides, tolerance=TOLERANCE):
	"""Compare what both companies of each pair recorded."""
	groups = defaultdict(lambda: {"seller": defaultdict(float), "buyer": defaultdict(float)})
	for side in sides:
		role = "seller" if side["company"] == side["seller"] else "buyer"
		groups[(side["kind"], side["seller"], side["buyer"], side["source"])][role][side["line"]] += float(
			side["amount"] or 0
		)

	order = {RESULT: 0, BALANCE: 1}
	pairs = []
	for key in sorted(groups, key=lambda k: (order[k[0]], *k[1:])):
		kind, seller, buyer, source = key
		lines = groups[key]
		seller_net, buyer_net = sum(lines["seller"].values()), sum(lines["buyer"].values())
		if abs(seller_net) < tolerance and abs(buyer_net) < tolerance:
			continue
		difference = seller_net + buyer_net
		if abs(seller_net) < tolerance or abs(buyer_net) < tolerance:
			status = ONE_SIDED
		else:
			status = MATCHED if abs(difference) < tolerance else DIFFERENT
		opposite = seller_net * buyer_net < 0
		pairs.append(
			{
				"kind": kind,
				"seller": seller,
				"buyer": buyer,
				"source": source,
				"seller_lines": {k: v for k, v in lines["seller"].items() if abs(v) >= 0.005},
				"buyer_lines": {k: v for k, v in lines["buyer"].items() if abs(v) >= 0.005},
				"seller_amount": seller_net,
				"buyer_amount": buyer_net,
				"difference": difference,
				"eliminated": min(abs(seller_net), abs(buyer_net)) if opposite else 0.0,
				"status": status,
			}
		)
	return pairs


def _scaled(lines, target):
	"""Scale the lines to a rounded total. The largest line takes the rounding remainder."""
	net = sum(lines.values())
	result = {line: round(amount * target / net, 2) for line, amount in lines.items()}
	largest = max(result, key=lambda line: (abs(result[line]), line))
	result[largest] = round(result[largest] + target - sum(result.values()), 2)
	return result


def draft_rows(pairs, kind):
	"""Balanced elimination rows for all pairs of one kind."""
	rows = []
	for pair in pairs:
		if pair["kind"] != kind or pair["eliminated"] < 0.005:
			continue
		amount = round(pair["eliminated"], 2)
		for side in ("seller", "buyer"):
			lines = pair[f"{side}_lines"]
			target = amount if pair[f"{side}_amount"] > 0 else -amount
			for line, value in sorted(_scaled(lines, target).items()):
				# the entry reverses what the company recorded
				if value:
					rows.append(
						{
							"line_item": line,
							"debit": -value if value < 0 else 0.0,
							"credit": value if value > 0 else 0.0,
							"description": f"{pair['seller']} > {pair['buyer']}",
						}
					)
	return rows
