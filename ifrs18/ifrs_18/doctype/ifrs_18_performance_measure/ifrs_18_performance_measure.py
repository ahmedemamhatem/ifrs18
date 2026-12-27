# Copyright (c) 2026, ifrs18 contributors
# License: GNU General Public License v3. See license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class IFRS18PerformanceMeasure(Document):
	def validate(self):
		for row in self.items:
			if row.basis == "Account":
				self.validate_account(row)
			elif row.basis == "Line Item":
				if (
					not row.line_item
					or frappe.get_cached_value("IFRS 18 Line Item", row.line_item, "statement")
					!= "Profit or Loss"
				):
					frappe.throw(_("Row {0}: choose a profit or loss line").format(row.idx))
			elif not row.posting_date or not flt(row.amount):
				frappe.throw(_("Row {0}: enter an amount and a date").format(row.idx))
			if not 0 <= flt(row.nci_percentage) <= 100:
				frappe.throw(
					_("Row {0}: Non-controlling Interest % must be between 0 and 100").format(row.idx)
				)

	def validate_account(self, row):
		account = frappe.db.get_value(
			"Account", row.account, ["company", "root_type", "is_group"], as_dict=True
		)
		if not account or account.company != self.company:
			frappe.throw(_("Row {0}: choose an account of {1}").format(row.idx, self.company))
		if account.is_group or account.root_type not in ("Income", "Expense"):
			frappe.throw(_("Row {0}: choose an income or expense ledger account").format(row.idx))
