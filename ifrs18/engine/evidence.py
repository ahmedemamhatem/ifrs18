# Copyright (c) 2026, ifrs18 contributors
# License: GNU General Public License v3. See license.txt

"""Evidence for suggestions beyond the account's own name. Pure Python, no Frappe.

* **Memory:** what reviewers approved for accounts with the same name, and for accounts in the same group.
* **Usage:** which vouchers and parties really post to the account.

Evidence changes a draft and its confidence. It never approves anything.
"""

import re
from collections import Counter, defaultdict

from ifrs18.engine.suggest import OTHER, _function_of, normalise

LEARNED_FIELDS = ("line_item", "nature", "function", "cash_flow_line", "oci_line")
MIN_ENTRIES = 5
MIN_SHARE = 0.8
MIN_SIBLINGS = 3
STOCK_VOUCHERS = ("Stock Entry", "Stock Reconciliation", "Delivery Note", "Purchase Receipt")

# (root type, feature, line to suggest, other lines that agree with the evidence, reason)
USAGE_RULES = (
	("Expense", "Depreciation Entry", "OP_DEP", ("OP_AMO", "OP_IMP"), "depreciation entries"),
	(
		"Expense",
		"Exchange Rate Revaluation",
		"OP_FX",
		("INV_FX", "INV_FX_CASH", "FIN_FX"),
		"exchange rate revaluations",
	),
	(
		"Income",
		"Exchange Rate Revaluation",
		"OP_FX",
		("INV_FX", "INV_FX_CASH", "FIN_FX"),
		"exchange rate revaluations",
	),
	("Expense", "stock", "OP_COS", ("OP_INVWD", "OP_MAT"), "stock vouchers"),
	("Income", "Sales Invoice", "OP_REV", ("OP_OTH_INC", "OP_INT_REV"), "sales invoices"),
	("Asset", "party:Customer", "BS_TR", ("BS_FA_NC", "BS_FA_C"), "customer balances"),
	("Asset", "party:Employee", "BS_TR", ("BS_FA_NC", "BS_FA_C", "BS_OTH_C"), "employee balances"),
	("Asset", "stock", "BS_INV", ("BS_PPE", "BS_BIO"), "stock vouchers"),
	("Asset", "Asset", "BS_PPE", ("BS_INTANG", "BS_IP", "BS_ROU"), "asset vouchers"),
	("Liability", "party:Supplier", "BS_TP", ("BS_OTH_LC",), "supplier balances"),
	("Liability", "party:Employee", "BS_TP", ("BS_EMP", "BS_PROV_C", "BS_OTH_LC"), "employee balances"),
)


def name_key(account_name):
	"""The name without numbers and punctuation, so "Rent 01" and "Rent - 02" are the same account."""
	return re.sub(r"\s+", " ", re.sub(r"[\d\W_]+", " ", normalise(account_name))).strip()


def build_memory(approved):
	"""Index approved mappings by name and by parent group.

	``approved`` holds dictionaries with ``account_name``, ``root_type``, ``parent_account`` and the
	classification fields.
	"""
	memory = {"name": defaultdict(Counter), "parent": defaultdict(Counter)}
	for mapping in approved:
		values = tuple(mapping.get(field) or None for field in LEARNED_FIELDS)
		if not mapping.get("line_item"):
			continue
		if key := name_key(mapping.get("account_name")):
			memory["name"][(mapping["root_type"], key)][values] += 1
		if mapping.get("parent_account"):
			memory["parent"][(mapping["root_type"], mapping["parent_account"])][values] += 1
	return memory


def recall(account, memory):
	"""Return ``(values, count, total, source)`` of the clearest earlier decision, or ``None``."""
	root = account.get("root_type")
	found = memory["name"].get((root, name_key(account.get("account_name"))))
	if found:
		values, count = _top(found)
		if count / sum(found.values()) >= MIN_SHARE:
			return values, count, sum(found.values()), "name"
	found = memory["parent"].get((root, account.get("parent_account")))
	if found and sum(found.values()) >= MIN_SIBLINGS:
		values, count = _top(found)
		if count / sum(found.values()) >= MIN_SHARE:
			return values, count, sum(found.values()), "parent"
	return None


def _top(counter):
	# a stable order, so equal counts always give the same answer
	return sorted(counter.items(), key=lambda item: (-item[1], str(item[0])))[0]


def usage_shares(rows):
	"""Share of entries for each voucher feature. ``rows`` have voucher_type, party_type, subtype, entries."""
	total = sum(int(r["entries"]) for r in rows)
	shares = Counter()
	for row in rows:
		count = int(row["entries"])
		shares[row.get("subtype") or row["voucher_type"]] += count
		if row["voucher_type"] in STOCK_VOUCHERS:
			shares["stock"] += count
		if row.get("party_type"):
			shares[f"party:{row['party_type']}"] += count
	return {feature: count / total for feature, count in shares.items()} if total else {}, total


def find_usage(account, rows):
	"""Return the first usage rule that clearly describes the account, or ``None``."""
	shares, total = usage_shares(rows)
	if total < MIN_ENTRIES:
		return None
	for root, feature, line, compatible, reason in USAGE_RULES:
		share = shares.get(feature, 0)
		if root == account.get("root_type") and share >= MIN_SHARE:
			return {"line_item": line, "compatible": (line, *compatible), "share": share, "reason": reason}
	return None


def improve(draft, account, parents=(), memory=None, usage_rows=()):
	"""Combine a rule-based draft with memory and usage."""
	draft = dict(draft)
	if memory and (found := recall(account, memory)):
		values, count, total, source = found
		draft.update(zip(LEARNED_FIELDS, values, strict=True))
		draft["confidence"] = (90 if count == 1 else 95) if source == "name" else 75
		where = "accounts with this name" if source == "name" else "accounts in the same group"
		draft["reason"] = f"approved before for {count} of {total} {where}"

	usage = find_usage(account, usage_rows)
	if not usage:
		return draft
	percent = f"{round(usage['share'] * 100)}% of entries are {usage['reason']}"
	if draft["line_item"] in usage["compatible"]:
		draft["confidence"] = min(draft["confidence"] + 10, 97)
		draft["reason"] += f"; {percent}"
	elif draft["confidence"] >= 70:
		# two good signals disagree, so a person has to look
		draft["confidence"] = 50
		draft["reason"] += f"; but {percent}, which suggests {usage['line_item']}"
	else:
		draft = {"line_item": usage["line_item"], "confidence": 72, "reason": percent}
		if usage["line_item"] in ("OP_COS", "OP_DEP"):
			draft["nature"] = (
				"Depreciation" if usage["line_item"] == "OP_DEP" else "Raw Materials and Consumables"
			)
			draft["function"] = (
				_function_of(account, parents) if usage["line_item"] == "OP_DEP" else "Cost of Sales"
			)
		elif usage["line_item"].startswith("OP_") and account.get("root_type") == "Expense":
			draft["nature"] = OTHER
	return draft


def usage_change(before, after, minimum=10):
	"""How far the use of an account moved, from 0 (same) to 1 (nothing in common).

	Returns ``None`` when either side has too few entries to say anything.
	"""

	def shares(rows):
		counts = Counter()
		for row in rows:
			counts[(row["voucher_type"], row.get("party_type") or "")] += int(row["entries"])
		return counts, sum(counts.values())

	(old, old_total), (new, new_total) = shares(before), shares(after)
	if old_total < minimum or new_total < minimum:
		return None
	keys = set(old) | set(new)
	return sum(abs(old[k] / old_total - new[k] / new_total) for k in keys) / 2
