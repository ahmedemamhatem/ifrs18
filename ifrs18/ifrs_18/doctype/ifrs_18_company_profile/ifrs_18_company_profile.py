# Copyright (c) 2026, ifrs18 contributors
# License: GNU General Public License v3. See license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt, getdate

MANDATORY_FROM = "2027-01-01"


class IFRS18CompanyProfile(Document):
	def validate(self):
		before = self.get_doc_before_save()
		if before and before.separate_approver and not self.separate_approver:
			self.check_can_relax()
		self.early_application = cint(getdate(self.first_application_date) < getdate(MANDATORY_FROM))
		if not self.provides_financing:
			self.cash_relates_to_financing = 0
			self.unrelated_financing_policy = "Financing"
		if not 0 <= flt(self.tax_rate) <= 100:
			frappe.throw(_("Statutory Tax Rate must be between 0 and 100"))
		has_activity = self.invests_in_financial_assets or self.invests_in_property or self.provides_financing
		if has_activity and not self.activity_evidence:
			frappe.msgprint(
				_("Record the evidence for the main business activity. Auditors will ask for it."),
				indicator="orange",
				alert=True,
			)

	def on_trash(self):
		if self.separate_approver and not frappe.flags.in_ifrs18_company_delete:
			self.check_can_relax()

	def check_can_relax(self):
		if "System Manager" not in frappe.get_roles():
			frappe.throw(
				_("Only a System Manager can remove the rule that another person approves"),
				frappe.PermissionError,
			)
