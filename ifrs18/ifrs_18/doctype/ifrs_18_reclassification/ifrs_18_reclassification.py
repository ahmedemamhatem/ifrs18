# Copyright (c) 2026, ifrs18 contributors
# License: GNU General Public License v3. See license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class IFRS18Reclassification(Document):
	def validate(self):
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
