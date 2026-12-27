# Copyright (c) 2026, ifrs18 contributors
# License: GNU General Public License v3. See license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class IFRS18FunctionRule(Document):
	def validate(self):
		if not self.account and not self.cost_center:
			frappe.throw(_("Enter an account, a cost center, or both"))
		for doctype, name in (("Account", self.account), ("Cost Center", self.cost_center)):
			if name and frappe.db.get_value(doctype, name, "company") != self.company:
				frappe.throw(_("{0} {1} does not belong to {2}").format(_(doctype), name, self.company))
		if self.account and frappe.db.get_value("Account", self.account, "is_group"):
			frappe.throw(_("Choose a ledger account, not a group"))
		if any(flt(row.percentage) <= 0 for row in self.allocations):
			frappe.throw(_("Each percentage must be greater than zero"))
		total = sum(flt(row.percentage) for row in self.allocations)
		if abs(total - 100) > 0.001:
			frappe.throw(_("Percentages must add up to 100. They add up to {0}.").format(flt(total, 3)))
		self.validate_duplicate()

	def validate_duplicate(self):
		if self.disabled:
			return
		others = frappe.get_all(
			"IFRS 18 Function Rule",
			filters={"company": self.company, "disabled": 0, "name": ["!=", self.name or ""]},
			fields=["name", "account", "cost_center"],
			order_by="name",
		)
		scope = (self.account or None, self.cost_center or None)
		for other in others:
			if (other.account or None, other.cost_center or None) == scope:
				frappe.throw(_("Rule {0} already covers this account and cost center").format(other.name))
