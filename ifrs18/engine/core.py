# Copyright (c) 2026, ifrs18 contributors
# License: GNU General Public License v3. See license.txt

"""Pure IFRS 18 calculation core.

Nothing in this module imports Frappe, so every rule here can be unit tested without a site.

Conventions
-----------
* A ledger row is ``{"account", "cost_center", "key", "amount"}`` where ``amount`` is debit minus credit
  and ``key`` identifies a column (a period, or a company in a consolidated statement).
* A *fact* is one classified slice of profit or loss. Its ``amount`` uses presentation sign:
  income is positive and expense is negative.
* ``catalog`` maps a line code to its definition, see ``setup_data/line_items.json``.
"""

import calendar
import json
import os
from collections import defaultdict
from datetime import date, timedelta

OPERATING = "Operating"
INVESTING = "Investing"
FINANCING = "Financing"
INCOME_TAXES = "Income Taxes"
DISCONTINUED = "Discontinued Operations"
CATEGORIES = (OPERATING, INVESTING, FINANCING, INCOME_TAXES, DISCONTINUED)

BY_NATURE = "By Nature"
BY_FUNCTION = "By Function"
MIXED = "Mixed"

PARA_83_NATURES = (
	"Depreciation",
	"Amortisation",
	"Employee Benefits",
	"Impairment of Non-financial Assets",
	"Inventory Write-downs",
)
OPDAI_NATURES = ("Depreciation", "Amortisation", "Impairment of Non-financial Assets")

UNMAPPED_BALANCE_LINE = {"Asset": "BS_UNM_A", "Liability": "BS_UNM_L", "Equity": "BS_UNM_E"}
UNMAPPED_LINES = {"OP_UNMAPPED", *UNMAPPED_BALANCE_LINE.values()}

DEFAULT_PROFILE = {
	"invests_in_financial_assets": 0,
	"invests_in_property": 0,
	"provides_financing": 0,
	"cash_relates_to_financing": 0,
	"unrelated_financing_policy": FINANCING,
	"fx_policy": "Trace to Source",
	"expense_presentation": BY_FUNCTION,
	"zakat_treatment": INCOME_TAXES,
	"interest_received_category": "Automatic",
	"interest_paid_category": "Automatic",
	"dividends_received_category": "Automatic",
}

SUBTOTALS = {
	"GROSS_PROFIT": "Gross profit",
	"OPDAI": "Operating profit before depreciation, amortisation and impairments",
	"OPERATING_PROFIT": "Operating profit or loss",
	"PBFIT": "Profit or loss before financing and income taxes",
	"PBT": "Profit or loss before income taxes",
	"PROFIT_CONTINUING": "Profit or loss from continuing operations",
	"PROFIT": "Profit or loss",
}


def load_standard_lines():
	path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "setup_data", "line_items.json")
	# nosemgrep: frappe-security-file-traversal -- fixed path inside the app, no user input
	with open(path, encoding="utf-8") as f:
		return json.load(f)


def build_catalog(lines):
	return {line["code"]: line for line in sorted(lines, key=lambda d: (d.get("sequence") or 0, d["code"]))}


def make_profile(values=None):
	return {**DEFAULT_PROFILE, **{k: v for k, v in (values or {}).items() if v is not None}}


# --------------------------------------------------------------------------- periods


def shift_months(value, months):
	"""Shift a date by whole months. A month-end stays a month-end."""
	index = value.year * 12 + value.month - 1 + months
	year, month = divmod(index, 12)
	month += 1
	last = calendar.monthrange(year, month)[1]
	is_month_end = value.day == calendar.monthrange(value.year, value.month)[1]
	return date(year, month, last if is_month_end else min(value.day, last))


def build_periods(from_date, to_date, periodicity="Whole Period", comparatives=1):
	"""Return the columns of a statement, current period first, then comparatives."""
	if from_date > to_date:
		raise ValueError("From Date must be on or before To Date")

	step = {"Whole Period": None, "Yearly": 12, "Half-Yearly": 6, "Quarterly": 3, "Monthly": 1}[periodicity]
	ranges = []
	if not step:
		ranges.append((from_date, to_date))
	else:
		start, count = from_date, 0
		while start <= to_date:
			count += 1
			following = shift_months(from_date, step * count)
			# shift_months keeps month-ends, so a range starting on a month-end stays contiguous
			ranges.append((start, min(following - timedelta(days=1), to_date)))
			start = following

	periods = []
	for years_back in range(int(comparatives or 0) + 1):
		for start, end in ranges:
			start, end = shift_months(start, -12 * years_back), shift_months(end, -12 * years_back)
			periods.append(
				{
					"key": f"p{start:%Y%m%d}_{end:%Y%m%d}",
					"from_date": start,
					"to_date": end,
					"is_comparative": bool(years_back),
				}
			)
	return periods


# --------------------------------------------------------------------------- mapping


def entry_applies(from_date, posting_date, period):
	"""Does a reclassification or elimination count in this period?

	Balance sheet amounts are cumulative, so an entry with a period start belongs to exactly one reporting
	period. Without one, it counts in every period that contains its date.
	"""
	if from_date:
		return from_date == period["from_date"] and posting_date == period["to_date"]
	return period["from_date"] <= posting_date <= period["to_date"]


def entry_overlaps(from_date, posting_date, period):
	return (from_date or posting_date) <= period["to_date"] and posting_date >= period["from_date"]


def resolve_mappings(accounts, mappings):
	"""Give every ledger account its own mapping, or that of its nearest mapped parent."""
	resolved = {}
	for name, account in accounts.items():
		if account.get("is_group"):
			continue
		current, seen = name, set()
		while current and current not in seen:
			seen.add(current)
			mapping = mappings.get(current)
			if mapping and mapping.get("line_item"):
				resolved[name] = {**mapping, "source": current, "inherited": current != name}
				break
			current = (accounts.get(current) or {}).get("parent_account")
	return resolved


def resolve_line(code, profile, catalog, financing_relation=None):
	"""Return the presented line after applying the entity's main business activities and policies.

	Interest on leases, pensions and provisions has no ``activity_rule``, so it always stays in the
	financing category, and equity-accounted results always stay in investing.
	"""
	line = catalog[code]
	rule = line.get("activity_rule")
	if not rule:
		return code

	to_operating = False
	policy_operating = profile["unrelated_financing_policy"] == OPERATING
	if rule == "Cash":
		to_operating = bool(profile["invests_in_financial_assets"]) or (
			bool(profile["provides_financing"])
			and (bool(profile["cash_relates_to_financing"]) or policy_operating)
		)
	elif rule == "Financial Assets":
		to_operating = bool(profile["invests_in_financial_assets"])
	elif rule == "Investment Property":
		to_operating = bool(profile["invests_in_property"])
	elif rule == "Borrowings":
		# "No" is the only answer that opens the policy choice. A liability whose purpose cannot be
		# distinguished goes to operating.
		to_operating = bool(profile["provides_financing"]) and (
			financing_relation != "No" or policy_operating
		)
	elif rule == "Zakat":
		to_operating = profile["zakat_treatment"] == OPERATING

	return line["operating_line"] if to_operating and line.get("operating_line") else code


def is_pbfit_prohibited(profile):
	"""The subtotal is not allowed when a lender puts unrelated borrowing costs in operating."""
	return bool(profile["provides_financing"]) and profile["unrelated_financing_policy"] == OPERATING


def get_allocations(account, cost_center, rules, cost_center_parents=None):
	"""Find the function split for an account and cost center.

	The most specific rule wins: account and cost center, then account only, then cost center only.
	Within the first and last group the nearest cost center in the tree wins.
	"""
	cost_center_parents = cost_center_parents or {}
	lineage, current = [], cost_center
	while current and current not in lineage:
		lineage.append(current)
		current = cost_center_parents.get(current)

	by_scope = {(rule.get("account") or None, rule.get("cost_center") or None): rule for rule in rules}
	candidates = [(account, cc) for cc in lineage] + [(account, None)] + [(None, cc) for cc in lineage]
	for scope in candidates:
		if scope in by_scope:
			return [(a["function"], float(a["percentage"]) / 100) for a in by_scope[scope]["allocations"]]
	return []


def presented_expense_line(line_code, nature, function, presentation, catalog):
	"""Move an operating expense to its nature or function line, depending on the chosen layout."""
	if catalog[line_code].get("line_group") != "Operating Expense":
		return line_code
	attribute, value = {BY_NATURE: ("nature", nature), BY_FUNCTION: ("function", function)}.get(
		presentation, (None, None)
	)
	if value:
		for code, line in catalog.items():
			if line["statement"] == "Profit or Loss" and line.get(attribute) == value:
				return code
	return line_code


def build_facts(rows, mappings, profile, catalog, rules=(), cost_center_parents=None):
	"""Classify profit or loss rows into facts. No amount is ever dropped."""
	facts = []
	for row in rows:
		mapping = mappings.get(row["account"]) or {}
		original = row.get("fx_line") or mapping.get("line_item")
		if not original or original not in catalog or catalog[original]["statement"] != "Profit or Loss":
			original = "OP_UNMAPPED"
		base = catalog[original]
		line = resolve_line(original, profile, catalog, mapping.get("relates_to_customer_financing"))
		nature = mapping.get("nature") or base.get("nature")
		amount = -float(row["amount"] or 0)

		splits = [(mapping.get("function") or base.get("function"), 1.0)]
		if base.get("line_group") == "Operating Expense":
			splits = (
				get_allocations(row["account"], row.get("cost_center"), rules, cost_center_parents) or splits
			)

		remaining = amount
		for index, (function, share) in enumerate(splits):
			# the last slice takes the remainder so that a split can never lose a fraction
			part = remaining if index == len(splits) - 1 else amount * share
			remaining -= part
			presented = presented_expense_line(
				line, nature, function, profile["expense_presentation"], catalog
			)
			facts.append(
				{
					"key": row["key"],
					"account": row["account"],
					"original_line": original,
					"line": presented,
					"category": catalog[presented]["category"],
					"nature": nature,
					"function": function,
					"ias1_caption": mapping.get("ias1_caption") or base.get("ias1_caption") or "Unmapped",
					"cash_flow_line": mapping.get("cash_flow_line"),
					"amount": part,
				}
			)
	return facts


def reclassification_facts(entries, profile, catalog):
	"""Turn ``from_line -> to_line`` entries into two equal and opposite facts."""
	facts = []
	for entry in entries:
		source = catalog[entry["from_line"]]
		if source["statement"] != "Profit or Loss":
			continue
		for code, sign in ((entry["from_line"], -1), (entry["to_line"], 1)):
			line = resolve_line(code, profile, catalog, entry.get("relates_to_customer_financing"))
			facts.append(
				{
					"key": entry["key"],
					"account": None,
					"reference": entry.get("reference"),
					"original_line": code,
					"line": line,
					"category": catalog[line]["category"],
					"nature": entry.get("nature") or catalog[code].get("nature"),
					"function": catalog[code].get("function"),
					"ias1_caption": source.get("ias1_caption") or "Unmapped",
					"cash_flow_line": None,
					"amount": sign * float(entry["amount"]),
				}
			)
	return facts


# --------------------------------------------------------------------------- foreign exchange


def attribute_fx(entries, fx_accounts, fx_line_by_account, is_revaluation=False):
	"""Decide which category caused the exchange difference in one voucher.

	Returns ``(shares, ambiguous)`` where ``shares`` maps an FX line to its fraction of the difference.
	A revaluation voucher restates each balance separately, so each account's net effect is exactly its
	share. In any other voucher the difference belongs to the settled item, not to the cash used to pay.
	"""
	net = defaultdict(float)
	for entry in entries:
		if entry["account"] not in fx_accounts:
			net[entry["account"]] += float(entry["amount"] or 0)

	if is_revaluation:
		by_line = defaultdict(float)
		for account, amount in net.items():
			by_line[fx_line_by_account.get(account)] += amount
		total = sum(by_line.values())
		if None in by_line or abs(total) < 0.005:
			lines = {line for line, amount in by_line.items() if line and abs(amount) >= 0.005}
			if None not in by_line and len(lines) == 1:
				return {lines.pop(): 1.0}, False
			return {"OP_FX": 1.0}, True
		return {line: amount / total for line, amount in by_line.items() if amount}, False

	lines = {fx_line_by_account.get(account) for account, amount in net.items() if abs(amount) >= 0.005}
	settled = lines - {"INV_FX_CASH"}
	if not settled and lines:
		return {"INV_FX_CASH": 1.0}, False
	if len(settled) == 1 and None not in settled:
		return {settled.pop(): 1.0}, False
	return {"OP_FX": 1.0}, True


# --------------------------------------------------------------------------- profit or loss


def pivot(records, field, keys):
	table = defaultdict(lambda: dict.fromkeys(keys, 0.0))
	for record in records:
		if record["key"] in table[record[field]]:
			table[record[field]][record["key"]] += record["amount"]
	return dict(table)


def sum_values(items, keys):
	total = dict.fromkeys(keys, 0.0)
	for values in items:
		for key in keys:
			total[key] += values.get(key, 0.0)
	return total


def compute_subtotals(facts, keys):
	by_category = pivot(facts, "category", keys)
	empty = dict.fromkeys(keys, 0.0)
	get = lambda name: by_category.get(name, empty)
	operating = get(OPERATING)
	dai = sum_values(
		(
			{f["key"]: f["amount"]}
			for f in facts
			if f["category"] == OPERATING and f["nature"] in OPDAI_NATURES
		),
		keys,
	)
	gross = sum_values(
		({f["key"]: f["amount"]} for f in facts if f["line"] in ("OP_REV", "OP_COS")),
		keys,
	)
	pbfit = sum_values([operating, get(INVESTING)], keys)
	pbt = sum_values([pbfit, get(FINANCING)], keys)
	continuing = sum_values([pbt, get(INCOME_TAXES)], keys)
	return {
		"GROSS_PROFIT": gross,
		"OPDAI": {key: operating[key] - dai[key] for key in keys},
		"OPERATING_PROFIT": operating,
		"PBFIT": pbfit,
		"PBT": pbt,
		"PROFIT_CONTINUING": continuing,
		"PROFIT": sum_values([continuing, get(DISCONTINUED)], keys),
	}


def _row(row_type, code, label, values=None, indent=0, **extra):
	return {"row_type": row_type, "code": code, "label": label, "values": values, "indent": indent, **extra}


def line_rows(facts, codes, keys, catalog, indent=1, show_accounts=True, show_zero=False, id_field="line"):
	"""Rows for the given lines, each followed by the accounts that make it up."""
	rows = []
	by_line = defaultdict(list)
	for fact in facts:
		by_line[fact[id_field]].append(fact)
	for code in codes:
		records = by_line.get(code) or []
		values = sum_values(({r["key"]: r["amount"]} for r in records), keys)
		if not records or (not show_zero and all(abs(v) < 0.005 for v in values.values())):
			continue
		rows.append(_row("line", code, catalog[code]["label"], values, indent, is_line=True))
		if show_accounts:
			for account, amounts in sorted(
				pivot([r for r in records if r.get("account")], "account", keys).items()
			):
				if show_zero or any(abs(v) >= 0.005 for v in amounts.values()):
					rows.append(_row("account", code, account, amounts, indent + 1, account=account))
			for reference, amounts in sorted(
				pivot([r for r in records if not r.get("account")], "reference", keys).items(),
				key=lambda item: str(item[0]),
			):
				rows.append(
					_row("adjustment", code, reference or "", amounts, indent + 1, reference=reference)
				)
	return rows


def statement_of_profit_or_loss(
	facts, keys, profile, catalog, show_gross_profit=True, show_opdai=False, **options
):
	subtotals = compute_subtotals(facts, keys)
	present = {fact["category"] for fact in facts}
	rows = []

	def lines(category, only=None, exclude=()):
		codes = [
			code
			for code, line in catalog.items()
			if line["statement"] == "Profit or Loss"
			and line["category"] == category
			and (only is None or code in only)
			and code not in exclude
		]
		return line_rows(facts, codes, keys, catalog, **options)

	def subtotal(code):
		rows.append(_row("subtotal", code, SUBTOTALS[code], subtotals[code], 0, bold=True))

	rows.append(_row("category", OPERATING, OPERATING, None, 0, bold=True))
	top = ("OP_REV", "OP_COS")
	has_gross = (
		show_gross_profit
		and profile["expense_presentation"] != BY_NATURE
		and {"OP_REV", "OP_COS"} <= {fact["line"] for fact in facts}
	)
	if has_gross:
		rows += lines(OPERATING, only=("OP_REV",)) + lines(OPERATING, only=("OP_COS",))
		subtotal("GROSS_PROFIT")
		rows += lines(OPERATING, exclude=top)
	else:
		rows += lines(OPERATING)
	if show_opdai:
		rows.append(_row("memo", "OPDAI", SUBTOTALS["OPDAI"], subtotals["OPDAI"], 1, italic=True))
	subtotal("OPERATING_PROFIT")

	if INVESTING in present:
		rows.append(_row("category", INVESTING, INVESTING, None, 0, bold=True))
		rows += lines(INVESTING)
	if is_pbfit_prohibited(profile):
		if INVESTING in present:
			rows.append(
				_row(
					"subtotal",
					"OP_AND_INV",
					"Operating profit and income and expenses from investments",
					subtotals["PBFIT"],
					0,
					bold=True,
				)
			)
	else:
		subtotal("PBFIT")

	if FINANCING in present:
		rows.append(_row("category", FINANCING, FINANCING, None, 0, bold=True))
		rows += lines(FINANCING)
	subtotal("PBT")

	if INCOME_TAXES in present:
		rows.append(_row("category", INCOME_TAXES, INCOME_TAXES, None, 0, bold=True))
		rows += lines(INCOME_TAXES)
	if DISCONTINUED in present:
		subtotal("PROFIT_CONTINUING")
		rows.append(_row("category", DISCONTINUED, DISCONTINUED, None, 0, bold=True))
		rows += lines(DISCONTINUED)
	subtotal("PROFIT")
	return rows, subtotals


def statement_of_comprehensive_income(profit, oci_records, keys, catalog, **options):
	rows = [_row("subtotal", "PROFIT", SUBTOTALS["PROFIT"], profit, 0, bold=True)]
	groups = []
	for category in ("Not Reclassified to Profit or Loss", "May Be Reclassified to Profit or Loss"):
		codes = [
			c
			for c, line in catalog.items()
			if line["statement"] == "Other Comprehensive Income" and line["category"] == category
		]
		section = line_rows(oci_records, codes, keys, catalog, **options)
		if section:
			total = sum_values((r["values"] for r in section if r["row_type"] == "line"), keys)
			groups.append(total)
			rows.append(_row("category", category, category, None, 0, bold=True))
			rows += section
			rows.append(_row("subtotal", f"TOTAL_{category}", f"Total: {category}", total, 0, bold=True))
	oci = sum_values(groups, keys)
	total = sum_values([profit, oci], keys)
	rows.append(_row("subtotal", "OCI", "Other comprehensive income", oci, 0, bold=True))
	rows.append(_row("subtotal", "TCI", "Total comprehensive income", total, 0, bold=True))
	return rows, {"OCI": oci, "TCI": total}


def nature_matrix(facts, keys, catalog):
	"""The five specified natures against every operating line, plus lines outside operating."""
	expense = [f for f in facts if f["nature"] in PARA_83_NATURES]
	operating = [f for f in expense if f["category"] == OPERATING]
	columns = [c for c in catalog if any(f["line"] == c for f in operating)]
	result = []
	for key in keys:
		for nature in PARA_83_NATURES:
			by_line = {
				c: -sum(
					f["amount"]
					for f in operating
					if f["key"] == key and f["nature"] == nature and f["line"] == c
				)
				for c in columns
			}
			outside = sorted(
				{
					f["line"]
					for f in expense
					if f["key"] == key and f["nature"] == nature and f["category"] != OPERATING
				}
			)
			outside_total = -sum(
				f["amount"]
				for f in expense
				if f["key"] == key and f["nature"] == nature and f["category"] != OPERATING
			)
			result.append(
				{
					"key": key,
					"nature": nature,
					"lines": by_line,
					"operating_total": sum(by_line.values()),
					"outside_total": outside_total,
					"total": sum(by_line.values()) + outside_total,
					"outside_lines": outside,
				}
			)
	return columns, result


def transition_reconciliation(facts, keys, catalog):
	"""Where every IAS 1 caption went, and where every IFRS 18 line came from."""
	cells = defaultdict(lambda: dict.fromkeys(keys, 0.0))
	for fact in facts:
		if fact["key"] in keys:
			cells[(fact["ias1_caption"], fact["line"])][fact["key"]] += fact["amount"]
	cells = {pair: v for pair, v in cells.items() if any(abs(x) >= 0.005 for x in v.values())}

	order = {code: index for index, code in enumerate(catalog)}
	captions = sorted(
		{caption for caption, _line in cells},
		key=lambda caption: min(order[line] for c, line in cells if c == caption),
	)
	lines = sorted({line for _caption, line in cells}, key=order.get)
	by_caption = [
		{
			"caption": caption,
			"total": sum_values((v for (c, _l), v in cells.items() if c == caption), keys),
			"parts": [(line, cells[(caption, line)]) for line in lines if (caption, line) in cells],
		}
		for caption in captions
	]
	by_line = [
		{
			"line": line,
			"category": catalog[line]["category"],
			"total": sum_values((v for (_c, name), v in cells.items() if name == line), keys),
			"parts": [(caption, cells[(caption, line)]) for caption in captions if (caption, line) in cells],
		}
		for line in lines
	]
	return by_caption, by_line


# --------------------------------------------------------------------------- management measures


def reconcile_measure(measure, facts, subtotals, keys, default_tax_rate=0.0):
	"""Reconcile one management-defined performance measure to its closest IFRS 18 subtotal.

	Each item *removes* an amount from the starting subtotal. The tax effect is what the item does to
	income tax, and the NCI effect is the share of the after-tax adjustment that belongs to NCI.
	"""
	scope = {
		"GROSS_PROFIT": lambda f: f["line"] in ("OP_REV", "OP_COS"),
		"OPDAI": lambda f: f["category"] == OPERATING and f["nature"] not in OPDAI_NATURES,
		"OPERATING_PROFIT": lambda f: f["category"] == OPERATING,
		"PBFIT": lambda f: f["category"] in (OPERATING, INVESTING),
		"PBT": lambda f: f["category"] in (OPERATING, INVESTING, FINANCING),
		"PROFIT_CONTINUING": lambda f: f["category"] != DISCONTINUED,
		"PROFIT": lambda f: True,
	}[measure["comparable_subtotal"]]

	start = dict(subtotals[measure["comparable_subtotal"]])
	items, warnings = [], []
	for item in measure["items"]:
		basis = item["basis"]
		if basis == "Fixed Amount":
			removed = {key: float((item.get("amounts") or {}).get(key, 0.0)) for key in keys}
		else:
			field, value = ("account", item["account"]) if basis == "Account" else ("line", item["line_item"])
			matching = [f for f in facts if f[field] == value]
			if any(not scope(f) for f in matching):
				warnings.append(item["label"])
			removed = sum_values(({f["key"]: f["amount"]} for f in matching if scope(f)), keys)

		adjustment = {key: -removed[key] for key in keys}
		method = item.get("tax_method") or "Statutory Rate"
		if method == "Manual":
			tax = {key: float((item.get("tax_amounts") or {}).get(key, 0.0)) for key in keys}
		else:
			rate = item.get("tax_rate")
			rate = float(default_tax_rate if rate in (None, "") else rate) / 100
			if method == "No Tax Effect":
				rate = 0.0
			tax = {key: -adjustment[key] * rate for key in keys}
		nci_share = float(item.get("nci_percentage") or 0) / 100
		items.append(
			{
				"label": item["label"],
				"adjustment": adjustment,
				"tax": tax,
				"nci": {key: (adjustment[key] + tax[key]) * nci_share for key in keys},
			}
		)
	total = sum_values([start, *(i["adjustment"] for i in items)], keys)
	return {"start": start, "items": items, "total": total, "warnings": warnings}
