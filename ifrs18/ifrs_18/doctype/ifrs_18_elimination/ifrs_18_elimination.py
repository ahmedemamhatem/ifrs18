# Copyright (c) 2026, ifrs18 contributors
# License: GNU General Public License v3. See license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate

from ifrs18.approval import check_submitter
from ifrs18.engine.consolidate import is_balanced


class IFRS18Elimination(Document):
	def validate(self):
		if not frappe.db.get_value("Company", self.company, "is_group"):
			frappe.throw(_("{0} is not a group company").format(self.company))
		has_position_lines = False
		for row in self.items:
			if flt(row.debit) < 0 or flt(row.credit) < 0 or bool(flt(row.debit)) == bool(flt(row.credit)):
				frappe.throw(_("Row {0}: enter either a debit or a credit").format(row.idx))
			statement = frappe.get_cached_value("IFRS 18 Line Item", row.line_item, "statement")
			if statement not in ("Profit or Loss", "Financial Position"):
				frappe.throw(_("Row {0}: choose a profit or loss or financial position line").format(row.idx))
			has_position_lines |= statement == "Financial Position"
			if row.line_item == "EQ_PROFIT":
				frappe.throw(_("Row {0}: the unclosed result is calculated automatically").format(row.idx))
		self.validate_period(has_position_lines)
		self.total_debit = sum(flt(row.debit) for row in self.items)
		self.total_credit = sum(flt(row.credit) for row in self.items)
		if not is_balanced([row.as_dict() for row in self.items]):
			frappe.throw(_("Total debit must equal total credit"))

	def validate_period(self, has_position_lines):
		if self.from_date and getdate(self.from_date) > getdate(self.posting_date):
			frappe.throw(_("Period Start must be on or before Posting Date"))
		if has_position_lines and not self.from_date:
			frappe.throw(
				_(
					"Enter Period Start. Balance sheet amounts are cumulative, so the entry must belong to one reporting period."
				)
			)

	def before_submit(self):
		check_submitter(self)
