# Copyright (c) 2026, ifrs18 contributors
# License: GNU General Public License v3. See license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate

from ifrs18.approval import check_submitter


class IFRS18Reclassification(Document):
	def validate(self):
		has_position_lines = False
		for row in self.items:
			lines = [
				frappe.get_cached_value("IFRS 18 Line Item", code, "statement")
				for code in (row.from_line, row.to_line)
			]
			if row.from_line == row.to_line:
				frappe.throw(_("Row {0}: choose two different lines").format(row.idx))
			if lines[0] != lines[1]:
				frappe.throw(_("Row {0}: both lines must belong to the same statement").format(row.idx))
			if lines[0] == "Other Comprehensive Income":
				frappe.throw(
					_("Row {0}: use the account mapping for other comprehensive income").format(row.idx)
				)
			if not flt(row.amount):
				frappe.throw(_("Row {0}: enter an amount").format(row.idx))
			has_position_lines |= lines[0] == "Financial Position"
		self.validate_period(has_position_lines)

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
