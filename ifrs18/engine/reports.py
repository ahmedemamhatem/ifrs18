# Copyright (c) 2026, ifrs18 contributors
# License: GNU General Public License v3. See license.txt

"""Turns engine results into Frappe report columns, rows, messages and summaries."""

import frappe
from frappe import _
from frappe.utils import cint, escape_html, flt, formatdate, getdate

from ifrs18.approval import is_restricted
from ifrs18.engine import cashflow, consolidate, core, position
from ifrs18.engine.gl import Ledger, check_company, get_catalog, get_periods, get_profile

MPM_STATEMENT = "Management-defined performance measures show management's view of one aspect of the financial performance of the entity as a whole. They are not necessarily comparable with measures of other entities that have similar labels or descriptions."
VAGUE_LINES = ("OP_OTH_INC", "OP_OTH_EXP")


def run(report, filters):
	"""Run one report by name. The single entry point for report files, export and snapshots."""
	filters = frappe._dict(filters or {})
	check_company(filters.get("company"))
	result = BUILDERS[report](filters)
	return {"message": None, "chart": None, "summary": None, **result}


def execute(report, filters):
	"""Return the tuple Frappe expects from a script report."""
	result = run(report, filters)
	return result["columns"], result["data"], result["message"], result["chart"], result["summary"]


# --------------------------------------------------------------------------- shared helpers


def line_label(line):
	if (frappe.local.lang or "").startswith("ar") and line.get("label_ar"):
		return line["label_ar"]
	return _(line["label"])


def currency_of(company):
	return frappe.get_cached_value("Company", company, "default_currency")


def amount_column(fieldname, label, width=160):
	return {
		"fieldname": fieldname,
		"label": label,
		"fieldtype": "Currency",
		"options": "currency",
		"width": width,
	}


def label_column(label=None, width=420):
	return {"fieldname": "label", "label": label or _("Line"), "fieldtype": "Data", "width": width}


def period_columns(periods, point_in_time=False):
	columns = []
	for period in periods:
		end = formatdate(period["to_date"])
		label = end if point_in_time else f"{formatdate(period['from_date'])} - {end}"
		columns.append(amount_column(period["key"], label, 190))
	return columns


def to_data(rows, catalog, accounts, currency, periods=None):
	dates = {}
	if periods:
		dates = {
			"from_date": min(p["from_date"] for p in periods if not p["is_comparative"]),
			"to_date": max(p["to_date"] for p in periods if not p["is_comparative"]),
		}
	data = []
	for row in rows:
		if row["row_type"] == "account":
			account = accounts.get(row["account"]) or {}
			number = account.get("account_number")
			label = f"{number} - {account.get('account_name')}" if number else account.get("account_name")
			label = label or row["account"]
		elif row.get("is_line") and row["code"] in catalog:
			label = line_label(catalog[row["code"]])
		elif row["label"].startswith("Total: "):
			label = f"{_('Total')}: {_(row['label'].removeprefix('Total: '))}"
		else:
			label = _(row["label"])
		data.append(
			{
				"label": label,
				"code": row["code"],
				"row_type": row["row_type"],
				"indent": row["indent"],
				"bold": cint(row.get("bold")),
				"italic": cint(row.get("italic")),
				"account": row.get("account"),
				"reference": row.get("reference"),
				"currency": currency,
				**dates,
				**{key: flt(value, 9) for key, value in (row["values"] or {}).items()},
			}
		)
	return data


def options_of(filters):
	return {
		"show_accounts": cint(filters.get("show_accounts", 1)),
		"show_zero": cint(filters.get("show_zero_values")),
	}


def keys_of(periods):
	return [p["key"] for p in periods]


def summary_card(label, value, currency, datatype="Currency"):
	indicator = "Green" if flt(value) >= 0 else "Red"
	return {
		"label": label,
		"value": value,
		"datatype": datatype,
		"currency": currency,
		"indicator": indicator,
	}


def build_message(ledgers, facts=(), balance=(), difference=None, extra=()):
	"""Everything a reader must know before relying on the figures."""
	notes = list(extra)
	if is_restricted():
		notes.insert(0, _("You can see only part of the ledger, so these figures are incomplete."))
	for ledger in ledgers:
		name = escape_html(ledger.company)
		if not ledger.profile["exists"]:
			notes.append(_("{0}: no IFRS 18 Company Profile, so default policies are used.").format(name))
		used = {f["account"] for f in facts} | {r.get("account") for r in balance}
		pending = [
			a
			for a in used
			if a in ledger.accounts and (ledger.mappings.get(a) or {}).get("status") == "Suggested"
		]
		if pending:
			notes.append(
				_("{0}: {1} accounts use mappings that nobody has approved.").format(name, len(pending))
			)
		if ledger.ambiguous_fx:
			notes.append(
				_(
					"{0}: {1} vouchers with exchange differences have more than one possible cause and are shown in operating."
				).format(name, len(ledger.ambiguous_fx))
			)
		if ledger.has_dimension_filter():
			notes.append(_("Reclassifications are left out because a dimension filter is active."))
		notes += [f"{name}: {note}" for note in entry_notes(ledger)]
	unmapped = {f["account"] for f in facts if f["line"] == "OP_UNMAPPED"} | {
		r.get("account") for r in balance if r["line"] in core.UNMAPPED_LINES
	}
	if unmapped - {None}:
		notes.append(
			_("{0} accounts are not mapped. See IFRS 18 Readiness and Exceptions.").format(
				len(unmapped - {None})
			)
		)
	if difference and any(abs(v) >= 0.01 for v in difference.values()):
		notes.append(
			"<b>{}</b>".format(
				_(
					"The statement does not balance. User permissions or a finance book filter may hide part of the ledger."
				)
			)
		)
	if not notes:
		return None
	return "<ul>{}</ul>".format("".join(f"<li>{note}</li>" for note in dict.fromkeys(notes)))


# --------------------------------------------------------------------------- single company


def profit_or_loss(filters):
	periods = get_periods(filters)
	keys, ledger = keys_of(periods), Ledger(filters.company, filters)
	facts = ledger.get_facts(periods)
	rows, totals = core.statement_of_profit_or_loss(
		facts,
		keys,
		ledger.profile,
		ledger.catalog,
		show_gross_profit=cint(filters.get("show_gross_profit", 1)),
		show_opdai=cint(filters.get("show_opdai")),
		**options_of(filters),
	)
	currency, first = currency_of(filters.company), keys[0]
	chronological = sorted(periods, key=lambda p: p["from_date"])
	return {
		"columns": [label_column(), *period_columns(periods)],
		"data": to_data(rows, ledger.catalog, ledger.accounts, currency, periods),
		"message": build_message([ledger], facts),
		"summary": [
			summary_card(_(label), totals[code][first], currency)
			for code, label in (
				("OPERATING_PROFIT", "Operating profit or loss"),
				("PBT", "Profit or loss before income taxes"),
				("PROFIT", "Profit or loss"),
			)
		],
		"chart": {
			"data": {
				"labels": [formatdate(p["to_date"]) for p in chronological],
				"datasets": [
					{
						"name": _(core.SUBTOTALS[code]),
						"values": [flt(totals[code][p["key"]], 2) for p in chronological],
					}
					for code in ("OPERATING_PROFIT", "PROFIT")
				],
			},
			"type": "bar",
			"fieldtype": "Currency",
			"options": currency,
		},
	}


def comprehensive_income(filters):
	periods = get_periods(filters)
	keys, ledger = keys_of(periods), Ledger(filters.company, filters)
	movements = ledger.get_movements(periods)
	facts = ledger.get_facts(periods, movements)
	profit = core.compute_subtotals(facts, keys)["PROFIT"]
	records = position.oci_records(movements, ledger.accounts, ledger.mappings, ledger.catalog)
	rows, totals = core.statement_of_comprehensive_income(
		profit, records, keys, ledger.catalog, **options_of(filters)
	)
	currency = currency_of(filters.company)
	return {
		"columns": [label_column(), *period_columns(periods)],
		"data": to_data(rows, ledger.catalog, ledger.accounts, currency, periods),
		"message": build_message([ledger], facts),
		"summary": [
			summary_card(_("Profit or loss"), profit[keys[0]], currency),
			summary_card(_("Total comprehensive income"), totals["TCI"][keys[0]], currency),
		],
	}


def financial_position(filters):
	periods = get_periods(filters)
	keys, ledger = keys_of(periods), Ledger(filters.company, filters)
	records = position.balance_records(
		ledger.get_balances(periods), ledger.accounts, ledger.mappings, ledger.catalog
	)
	records += position.reclassification_records(ledger.get_reclassifications(periods), ledger.catalog)
	rows, totals = position.statement_of_financial_position(
		records, keys, ledger.catalog, **options_of(filters)
	)
	currency = currency_of(filters.company)
	return {
		"columns": [label_column(), *period_columns(periods, point_in_time=True)],
		"data": to_data(rows, ledger.catalog, ledger.accounts, currency, periods),
		"message": build_message([ledger], balance=records, difference=totals["DIFFERENCE"]),
		"summary": [
			summary_card(_("Total assets"), totals["TOTAL_ASSETS"][keys[0]], currency),
			summary_card(_("Total liabilities"), totals["TOTAL_LIABILITIES"][keys[0]], currency),
			summary_card(_("Equity"), totals["Equity"][keys[0]], currency),
		],
	}


def compute_cash_flows(ledger, periods, movements, facts, balances, **options):
	keys = keys_of(periods)
	records, cash_accounts = cashflow.cash_flow_records(
		facts, movements, ledger.accounts, ledger.mappings, ledger.profile, ledger.catalog
	)
	records += cashflow.reclassification_records(ledger.get_reclassifications(periods), ledger.catalog)

	closing, change = dict.fromkeys(keys, 0.0), dict.fromkeys(keys, 0.0)
	for row in balances:
		account = ledger.accounts[row["account"]]
		if account.root_type in ("Income", "Expense"):
			continue
		line = position.balance_line(account, ledger.mappings.get(row["account"]), ledger.catalog)
		if ledger.catalog[line].get("is_cash"):
			closing[row["key"]] += row["amount"]
	for row in movements:
		if row["account"] in cash_accounts:
			change[row["key"]] += row["amount"]
	opening = {key: closing[key] - change[key] for key in keys}
	return cashflow.statement_of_cash_flows(records, opening, closing, keys, ledger.catalog, **options)


def cash_flows(filters):
	periods = get_periods(filters)
	keys, ledger = keys_of(periods), Ledger(filters.company, filters)
	movements = ledger.get_movements(periods)
	facts = ledger.get_facts(periods, movements)
	rows, totals = compute_cash_flows(
		ledger, periods, movements, facts, ledger.get_balances(periods), **options_of(filters)
	)
	currency = currency_of(filters.company)
	return {
		"columns": [label_column(), *period_columns(periods)],
		"data": to_data(rows, ledger.catalog, ledger.accounts, currency, periods),
		"message": build_message([ledger], facts, difference=totals["DIFFERENCE"]),
		"summary": [
			summary_card(_(label), totals[code][keys[0]], currency)
			for code, label in (
				("CFO", "Net cash from operating activities"),
				("CFI", "Net cash from investing activities"),
				("CFF", "Net cash from financing activities"),
			)
		],
	}


def changes_in_equity(filters):
	periods = get_periods(filters)
	ledger = Ledger(filters.company, filters)
	movements = ledger.get_movements(periods)
	facts = ledger.get_facts(periods, movements)
	profit = core.compute_subtotals(facts, keys_of(periods))["PROFIT"]
	closing = position.balance_records(
		ledger.get_balances(periods), ledger.accounts, ledger.mappings, ledger.catalog
	)
	moved = position.reclassification_records(ledger.get_reclassifications(periods), ledger.catalog)
	currency = currency_of(filters.company)
	used, tables = set(), []
	for period in periods:
		components, table = position.statement_of_changes_in_equity(
			closing,
			movements,
			profit[period["key"]],
			ledger.accounts,
			ledger.mappings,
			ledger.catalog,
			period["key"],
			moved,
		)
		used.update(components)
		tables.append((period, table))

	data = []
	for period, table in tables:
		heading = f"{formatdate(period['from_date'])} - {formatdate(period['to_date'])}"
		data.append(
			{
				"label": heading,
				"code": period["key"],
				"row_type": "category",
				"indent": 0,
				"bold": 1,
				"currency": currency,
			}
		)
		for row in table:
			data.append(
				{
					"label": _(row["label"]),
					"code": row["code"],
					"row_type": "line",
					"indent": 1,
					"bold": cint(row["bold"]),
					"currency": currency,
					"total": flt(row["total"], 9),
					**{code.lower(): flt(value, 9) for code, value in row["values"].items()},
				}
			)
	columns = [label_column(_("Movement"), 320)]
	columns += [
		amount_column(code.lower(), line_label(line)) for code, line in ledger.catalog.items() if code in used
	]
	columns.append(amount_column("total", _("Total Equity")))
	return {"columns": columns, "data": data, "message": build_message([ledger], facts)}


def expenses_by_nature(filters):
	periods = get_periods(filters)
	ledger = Ledger(filters.company, filters)
	facts = ledger.get_facts(periods)
	codes, matrix = core.nature_matrix(facts, keys_of(periods), ledger.catalog)
	currency = currency_of(filters.company)
	by_key = {p["key"]: p for p in periods}
	data, current = [], None
	for row in matrix:
		if row["key"] != current:
			current = row["key"]
			period = by_key[current]
			data.append(
				{
					"label": f"{formatdate(period['from_date'])} - {formatdate(period['to_date'])}",
					"code": current,
					"row_type": "category",
					"indent": 0,
					"bold": 1,
					"currency": currency,
				}
			)
		data.append(
			{
				"label": _(row["nature"]),
				"code": row["nature"],
				"row_type": "line",
				"indent": 1,
				"currency": currency,
				"operating_total": flt(row["operating_total"], 9),
				"outside_total": flt(row["outside_total"], 9),
				"total": flt(row["total"], 9),
				"outside_lines": ", ".join(line_label(ledger.catalog[c]) for c in row["outside_lines"]),
				**{code.lower(): flt(value, 9) for code, value in row["lines"].items()},
			}
		)
	columns = [label_column(_("Nature"), 300)]
	columns += [amount_column(code.lower(), line_label(ledger.catalog[code])) for code in codes]
	columns += [
		amount_column("operating_total", _("Total Operating")),
		amount_column("outside_total", _("Outside Operating")),
		amount_column("total", _("Total")),
		{
			"fieldname": "outside_lines",
			"label": _("Lines Outside Operating"),
			"fieldtype": "Data",
			"width": 260,
		},
	]
	note = _(
		"Amounts come from expense accounts. Costs capitalised into inventory or assets are not included and must be described in the note."
	)
	return {"columns": columns, "data": data, "message": build_message([ledger], facts, extra=[note])}


def get_measures(company, periods):
	measures = []
	for name in frappe.get_all(
		"IFRS 18 Performance Measure",
		filters={"company": company, "disabled": 0},
		pluck="name",
		order_by="name asc",
	):
		doc = frappe.get_cached_doc("IFRS 18 Performance Measure", name)
		items = []
		for row in doc.items:
			inside = [
				p["key"]
				for p in periods
				if row.posting_date and p["from_date"] <= getdate(row.posting_date) <= p["to_date"]
			]
			items.append(
				{
					**row.as_dict(),
					"amounts": {key: flt(row.amount) for key in inside},
					"tax_amounts": {
						key: flt(row.tax_amount)
						for key in (inside if row.basis == "Fixed Amount" else [periods[0]["key"]])
					},
					"tax_rate": flt(row.tax_rate) or None,
				}
			)
		measures.append((doc, {"comparable_subtotal": doc.comparable_subtotal, "items": items}))
	return measures


def performance_measures(filters):
	periods = get_periods(filters)
	keys, ledger = keys_of(periods), Ledger(filters.company, filters)
	facts = ledger.get_facts(periods)
	subtotals = core.compute_subtotals(facts, keys)
	currency = currency_of(filters.company)
	data, extra = [], []

	def add(label, row_type="line", indent=0, bold=0, code=None, **values):
		data.append(
			{
				"label": label,
				"code": code,
				"row_type": row_type,
				"indent": indent,
				"bold": bold,
				"currency": currency,
				**values,
			}
		)

	measures = get_measures(filters.company, periods)
	for doc, measure in measures:
		result = core.reconcile_measure(measure, facts, subtotals, keys, ledger.profile["tax_rate"])
		add(doc.measure_name, "category", bold=1, code=doc.name)
		for label, text in (
			(_("Aspect of performance"), doc.description),
			(_("Why it is useful"), doc.usefulness),
			(_("Calculation"), doc.calculation),
			(_("Tax effects"), doc.tax_effect_method),
			(_("Changes"), doc.changes),
		):
			if text:
				add(f"{label}: {text}", "text", 1)
		add(
			_(core.SUBTOTALS[doc.comparable_subtotal]),
			indent=1,
			code=doc.comparable_subtotal,
			**{k: flt(v, 9) for k, v in result["start"].items()},
		)
		for index, item in enumerate(result["items"]):
			values = {}
			for key in keys:
				values[key] = flt(item["adjustment"][key], 9)
				values[f"tax_{key}"] = flt(item["tax"][key], 9)
				values[f"nci_{key}"] = flt(item["nci"][key], 9)
			add(item["label"], indent=2, code=f"{doc.name}-{index + 1}", **values)
		add(
			doc.measure_name,
			"subtotal",
			1,
			1,
			f"{doc.name}-total",
			**{k: flt(v, 9) for k, v in result["total"].items()},
		)
		if result["warnings"]:
			extra.append(
				_("{0}: these items are not part of the starting subtotal and were not adjusted: {1}").format(
					escape_html(doc.measure_name), escape_html(", ".join(result["warnings"]))
				)
			)

	columns = [label_column(_("Measure"), 460)]
	for period in periods:
		label = f"{formatdate(period['from_date'])} - {formatdate(period['to_date'])}"
		columns += [
			amount_column(period["key"], label, 190),
			amount_column(f"tax_{period['key']}", _("Tax Effect"), 130),
			amount_column(f"nci_{period['key']}", _("NCI Effect"), 130),
		]
	extra.insert(
		0, _(MPM_STATEMENT) if measures else _("No performance measures have been set up for this company.")
	)
	return {"columns": columns, "data": data, "message": build_message([ledger], facts, extra=extra)}


def transition(filters):
	periods = get_periods(filters)
	keys, ledger = keys_of(periods), Ledger(filters.company, filters)
	facts = ledger.get_facts(periods)
	by_caption, by_line = core.transition_reconciliation(facts, keys, ledger.catalog)
	currency = currency_of(filters.company)
	empty = dict.fromkeys(keys, 0.0)
	data = []

	def add(label, before, after, row_type="line", indent=0, bold=0, code=None):
		row = {
			"label": label,
			"code": code,
			"row_type": row_type,
			"indent": indent,
			"bold": bold,
			"currency": currency,
		}
		for key in keys:
			row[f"ias1_{key}"] = flt(before[key], 9) if before else None
			row[f"ifrs18_{key}"] = flt(after[key], 9) if after else None
		data.append(row)

	add(_("Where each IAS 1 line went"), None, None, "category", bold=1, code="FROM")
	for item in by_caption:
		add(_(item["caption"]), item["total"], None, indent=1, bold=1, code=item["caption"])
		for line, values in item["parts"]:
			add(line_label(ledger.catalog[line]), None, values, "detail", 2, code=line)
	add(_("Where each IFRS 18 line came from"), None, None, "category", bold=1, code="TO")
	for item in by_line:
		label = f"{line_label(ledger.catalog[item['line']])} ({_(item['category'])})"
		add(label, None, item["total"], indent=1, bold=1, code=item["line"])
		for caption, values in item["parts"]:
			add(_(caption), values, None, "detail", 2, code=caption)
	profit = core.sum_values((c["total"] for c in by_caption), keys) if by_caption else empty
	restated = core.sum_values((i["total"] for i in by_line), keys) if by_line else empty
	add(_("Profit or loss"), profit, restated, "subtotal", bold=1, code="PROFIT")

	columns = [label_column()]
	for period in periods:
		label = f"{formatdate(period['from_date'])} - {formatdate(period['to_date'])}"
		columns += [
			amount_column(f"ias1_{period['key']}", f"IAS 1: {label}", 210),
			amount_column(f"ifrs18_{period['key']}", f"IFRS 18: {label}", 210),
		]
	note = _(
		"Compare the IAS 1 columns with your issued financial statements before you publish this reconciliation."
	)
	return {"columns": columns, "data": data, "message": build_message([ledger], facts, extra=[note])}


# --------------------------------------------------------------------------- group


def get_group(filters):
	check_company(filters.company)
	parent = frappe.db.get_value(
		"Company", filters.company, ["lft", "rgt", "is_group", "default_currency"], as_dict=True
	)
	if not parent.is_group:
		frappe.throw(_("{0} is not a group company").format(filters.company))
	companies = frappe.get_all(
		"Company",
		filters={"lft": [">=", parent.lft], "rgt": ["<=", parent.rgt]},
		fields=["name", "default_currency"],
		order_by="lft asc",
	)
	foreign = [c.name for c in companies if c.default_currency != parent.default_currency]
	if foreign:
		frappe.throw(
			_("These companies use another currency and cannot be consolidated here: {0}").format(
				", ".join(foreign)
			)
		)
	profile, catalog = get_profile(filters.company), get_catalog()
	return [Ledger(c.name, filters, catalog, profile) for c in companies], profile, catalog


def get_elimination_names(company, period):
	"""Return ``(names that count in the period, names that belong to an overlapping period)``."""
	matching, other = [], []
	for row in frappe.get_all(
		"IFRS 18 Elimination",
		filters={"company": company, "docstatus": 1, "posting_date": [">=", period["from_date"]]},
		fields=["name", "from_date", "posting_date"],
		order_by="posting_date asc, name asc",
	):
		dates = (getdate(row.from_date) if row.from_date else None, getdate(row.posting_date))
		if core.entry_applies(*dates, period):
			matching.append(row.name)
		elif core.entry_overlaps(*dates, period):
			other.append(row.name)
	return matching, other


def get_eliminations(company, period):
	entries = []
	for name in get_elimination_names(company, period)[0]:
		doc = frappe.get_cached_doc("IFRS 18 Elimination", name)
		entries.append(
			{
				"name": name,
				"from_date": doc.from_date,
				"rows": [r.as_dict() for r in doc.items],
				"nci_profit": flt(doc.nci_profit),
			}
		)
	return entries


def collect_group(filters, get_records, get_elimination_records):
	"""Company, elimination and total columns for the current period; only totals for comparatives."""
	filters.periodicity = "Whole Period"
	periods = get_periods(filters)
	ledgers, profile, catalog = get_group(filters)
	records, keys, columns, nci = [], [], [], {}
	others, undated = set(), set()
	for index, ledger in enumerate(ledgers):
		keys.append(f"c{index}")
		columns.append((f"c{index}", ledger.company))
	keys += [consolidate.ELIMINATIONS, consolidate.GROUP]
	columns += [(consolidate.ELIMINATIONS, _("Eliminations")), (consolidate.GROUP, _("Group"))]

	for number, period in enumerate(periods):
		entries = get_eliminations(filters.company, period)
		current = []
		for index, ledger in enumerate(ledgers):
			current += [{**r, "key": f"c{index}"} for r in get_records(ledger, [period])]
		current += get_elimination_records(entries, catalog)
		if number == 0:
			key = consolidate.GROUP
			records += consolidate.with_group_total(current)
		else:
			key = f"prior{number}"
			keys.append(key)
			columns.append((key, _("Group {0}").format(formatdate(period["to_date"]))))
			records += [{**r, "key": key} for r in current]
		nci[key] = sum(e["nci_profit"] for e in entries)
		others |= set(get_elimination_names(filters.company, period)[1])
		undated |= {
			e["name"]
			for e in entries
			if not e["from_date"]
			and any(catalog[r["line_item"]]["statement"] == "Financial Position" for r in e["rows"])
		}
	return frappe._dict(
		other_period_entries=others,
		undated_entries=undated,
		periods=periods,
		ledgers=ledgers,
		profile=profile,
		catalog=catalog,
		records=records,
		column_keys=keys,
		columns=columns,
		nci=nci,
	)


def group_result(filters, group, rows, message):
	accounts = {}
	for ledger in group.ledgers:
		accounts.update(ledger.accounts)
	data = to_data(rows, group.catalog, accounts, currency_of(filters.company), group.periods)
	columns = [label_column(), *(amount_column(key, label, 170) for key, label in group.columns)]
	return {"columns": columns, "data": data, "message": message}


def consolidated_profit_or_loss(filters):
	group = collect_group(
		filters, lambda ledger, periods: ledger.get_facts(periods), consolidate.elimination_facts
	)
	rows, totals = core.statement_of_profit_or_loss(
		group.records, group.column_keys, group.profile, group.catalog, **options_of(filters)
	)
	nci = {key: group.nci.get(key, 0.0) for key in group.column_keys}
	group_keys = [k for k in group.column_keys if k in group.nci]
	rows.append(core._row("category", "ATTRIBUTABLE", "Attributable to", None, 0, bold=True))
	rows.append(
		core._row(
			"line", "OWNERS", "Owners of the parent", {k: totals["PROFIT"][k] - nci[k] for k in group_keys}, 1
		)
	)
	rows.append(core._row("line", "NCI", "Non-controlling interests", {k: nci[k] for k in group_keys}, 1))
	message = build_message(group.ledgers, group.records, extra=group_notes(group))
	return group_result(filters, group, rows, message)


def consolidated_financial_position(filters):
	def get_records(ledger, periods):
		records = position.balance_records(
			ledger.get_balances(periods), ledger.accounts, ledger.mappings, ledger.catalog
		)
		return records + position.reclassification_records(
			ledger.get_reclassifications(periods), ledger.catalog
		)

	group = collect_group(filters, get_records, consolidate.elimination_balance_records)
	rows, totals = position.statement_of_financial_position(
		group.records, group.column_keys, group.catalog, **options_of(filters)
	)
	message = build_message(
		group.ledgers, balance=group.records, difference=totals["DIFFERENCE"], extra=group_notes(group)
	)
	return group_result(filters, group, rows, message)


def entry_notes(source):
	"""Warn about reclassifications or eliminations that are left out, or that may count twice."""
	notes = []
	if source.other_period_entries:
		notes.append(
			_("{0} submitted entries belong to another reporting period and are not included.").format(
				len(source.other_period_entries)
			)
		)
	if source.undated_entries:
		notes.append(
			_(
				"{0} entries with balance sheet lines have no period start and may count more than once. Amend them."
			).format(len(source.undated_entries))
		)
	return notes


def group_notes(group):
	notes = entry_notes(group)
	if any(r["key"] == consolidate.ELIMINATIONS for r in group.records):
		return notes
	return [
		*notes,
		_(
			"No submitted eliminations exist for this period. Without them this is a combination, not a consolidation."
		),
	]


# --------------------------------------------------------------------------- readiness


def vague_lines(facts):
	"""Lines labelled "other" that hold more than 10% of operating expenses."""
	expenses = sum(-f["amount"] for f in facts if f["category"] == core.OPERATING and f["amount"] < 0)
	totals = [(code, sum(abs(f["amount"]) for f in facts if f["line"] == code)) for code in VAGUE_LINES]
	return [(code, total) for code, total in totals if expenses and total > expenses * 0.1]


def readiness(filters):
	from ifrs18.engine.gl import get_used_accounts
	from ifrs18.engine.suggest import has_type_conflict

	filters.comparatives, filters.periodicity = 0, "Whole Period"
	periods = get_periods(filters)
	ledger = Ledger(filters.company, filters)
	balances = {r["account"]: r["amount"] for r in ledger.get_balances(periods)}
	facts = ledger.get_facts(periods)
	currency, data = currency_of(filters.company), []

	def add(severity, issue, action, doctype=None, name=None, amount=None):
		data.append(
			{
				"severity": _(severity),
				"level": severity,
				"issue": issue,
				"reference_doctype": doctype,
				"reference_name": name,
				"amount": amount,
				"action": action,
				"currency": currency,
			}
		)

	if not ledger.profile["exists"]:
		add(
			"High",
			_("The company has no IFRS 18 profile"),
			_("Record main business activities and policies"),
			"Company",
			filters.company,
		)

	for account in get_used_accounts(filters.company):
		if account not in ledger.accounts:
			continue
		mapping, amount = ledger.mappings.get(account), balances.get(account)
		if not mapping:
			add(
				"High",
				_("Account is not mapped"),
				_("Create or suggest a mapping"),
				"Account",
				account,
				amount,
			)
			continue
		if mapping["status"] != "Approved":
			add(
				"Medium",
				_("Mapping is waiting for approval"),
				_("Review and approve"),
				"Account",
				account,
				amount,
			)
		if has_type_conflict(ledger.accounts[account]):
			add(
				"Low",
				_("Account type {0} does not fit a {1} account").format(
					_(ledger.accounts[account].account_type), _(ledger.accounts[account].root_type)
				),
				_("Correct the account type in the chart of accounts"),
				"Account",
				account,
				amount,
			)
		line = ledger.catalog.get(mapping["line_item"]) or {}
		if line.get("is_cash") and flt(amount) < -0.005:
			add(
				"Medium",
				_("Cash account has a credit balance"),
				_("Check whether this is an overdraft that belongs in borrowings"),
				"Account",
				account,
				amount,
			)
		if line.get("line_group") == "Operating Expense" and not (
			mapping.get("nature") or line.get("nature")
		):
			add(
				"Medium",
				_("Expense has no nature"),
				_("Set the nature for the note on expenses by nature"),
				"Account",
				account,
				amount,
			)

	for code, total in vague_lines(facts):
		add(
			"Medium",
			_("{0} is more than 10% of operating expenses").format(line_label(ledger.catalog[code])),
			_("Use a more informative label or disclose what it contains"),
			"IFRS 18 Line Item",
			code,
			total,
		)
	for doctype, name in ledger.ambiguous_fx[:100]:
		add(
			"Low",
			_("The cause of an exchange difference is unclear"),
			_("Shown in operating. Reclassify it if it is material."),
			doctype,
			name,
		)
	for name in frappe.get_all(
		"IFRS 18 Statement Snapshot",
		filters={"company": filters.company, "docstatus": 1, "status": "Ledger Changed"},
		pluck="name",
		order_by="name asc",
	):
		add(
			"High",
			_("The ledger changed after a statement was issued"),
			_("Find the change and decide whether to restate"),
			"IFRS 18 Statement Snapshot",
			name,
		)

	profit = sum(f["amount"] for f in facts)
	ledger_profit = -sum(
		r["amount"] for r in ledger.get_movements(periods) if ledger.is_profit_or_loss(r["account"])
	)
	if abs(profit - ledger_profit) >= 0.01:
		add(
			"High",
			_("Profit differs from the ledger"),
			_("Report this as a defect"),
			None,
			None,
			profit - ledger_profit,
		)

	order = {"High": 0, "Medium": 1, "Low": 2}
	data.sort(key=lambda d: (order[d["level"]], -abs(flt(d["amount"]))))
	counts = {level: sum(d["level"] == level for d in data) for level in order}
	columns = [
		{"fieldname": "severity", "label": _("Severity"), "fieldtype": "Data", "width": 110},
		{"fieldname": "issue", "label": _("Issue"), "fieldtype": "Data", "width": 360},
		{"fieldname": "reference_doctype", "label": _("Type"), "fieldtype": "Data", "width": 130},
		{
			"fieldname": "reference_name",
			"label": _("Reference"),
			"fieldtype": "Dynamic Link",
			"options": "reference_doctype",
			"width": 280,
		},
		amount_column("amount", _("Balance or Amount"), 150),
		{"fieldname": "action", "label": _("What to Do"), "fieldtype": "Data", "width": 380},
	]
	colours = {"High": "Red", "Medium": "Orange", "Low": "Blue"}
	return {
		"columns": columns,
		"data": data,
		"summary": [
			{
				"label": _(level),
				"value": counts[level],
				"datatype": "Int",
				"indicator": colours[level] if counts[level] else "Green",
			}
			for level in order
		],
	}


# review.py uses the helpers above, so it is imported when it is needed


def compliance(filters):
	from ifrs18.engine import review

	return review.compliance(filters)


def movements(filters):
	from ifrs18.engine import review

	return review.movements(filters)


def intercompany(filters):
	from ifrs18.engine import review

	return review.intercompany_matching(filters)


BUILDERS = {
	"IFRS 18 Statement of Profit or Loss": profit_or_loss,
	"IFRS 18 Statement of Comprehensive Income": comprehensive_income,
	"IFRS 18 Statement of Financial Position": financial_position,
	"IFRS 18 Statement of Cash Flows": cash_flows,
	"IFRS 18 Statement of Changes in Equity": changes_in_equity,
	"IFRS 18 Operating Expenses by Nature": expenses_by_nature,
	"IFRS 18 Performance Measure Reconciliation": performance_measures,
	"IFRS 18 Transition Reconciliation": transition,
	"IFRS 18 Consolidated Profit or Loss": consolidated_profit_or_loss,
	"IFRS 18 Consolidated Financial Position": consolidated_financial_position,
	"IFRS 18 Readiness and Exceptions": readiness,
	"IFRS 18 Compliance Check": compliance,
	"IFRS 18 Unusual Movements": movements,
	"IFRS 18 Intercompany Matching": intercompany,
}
