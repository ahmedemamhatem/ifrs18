# Copyright (c) 2026, ifrs18 contributors
# License: GNU General Public License v3. See license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime

from ifrs18.approval import check_second_person

APPROVER_ROLES = {"IFRS 18 Reviewer", "System Manager"}
CLASSIFICATION_FIELDS = (
	"line_item",
	"nature",
	"function",
	"ias1_caption",
	"cash_flow_line",
	"oci_line",
	"fx_category",
	"relates_to_customer_financing",
)


class IFRS18AccountMapping(Document):
	def validate(self):
		account = frappe.db.get_value(
			"Account", self.account, ["company", "root_type", "is_group", "account_name"], as_dict=True
		)
		if account.company != self.company:
			frappe.throw(_("Account {0} does not belong to company {1}").format(self.account, self.company))
		self.root_type, self.is_group = account.root_type, account.is_group
		self.account_name = account.account_name
		self.validate_lines()
		self.validate_status()

	def validate_lines(self):
		expected = {"line_item": self.expected_statement(), "cash_flow_line": "Cash Flows"}
		expected["oci_line"] = "Other Comprehensive Income"
		for field, statement in expected.items():
			if not self.get(field):
				continue
			line = frappe.get_cached_value(
				"IFRS 18 Line Item", self.get(field), ["statement", "category"], as_dict=True
			)
			if line.statement != statement:
				frappe.throw(
					_("{0}: line {1} belongs to {2}, but {3} is required").format(
						self.account, self.get(field), _(line.statement), _(statement)
					)
				)
			if field == "line_item" and statement == "Financial Position":
				self.warn_about_side(line.category)
		if self.oci_line and self.root_type != "Equity":
			frappe.throw(_("Only equity accounts can have an other comprehensive income line"))

	def expected_statement(self):
		return "Profit or Loss" if self.root_type in ("Income", "Expense") else "Financial Position"

	def warn_about_side(self, category):
		side = {"Asset": "Assets", "Liability": "Liabilities", "Equity": "Equity"}[self.root_type]
		if not category.endswith(side):
			frappe.msgprint(
				_("{0} is a {1} account but is presented under {2}").format(
					self.account, _(self.root_type), _(category)
				),
				indicator="orange",
				alert=True,
			)

	def validate_status(self):
		before = self.get_doc_before_save()
		was_approved = bool(before and before.status == "Approved")
		is_changed = not before or any(self.has_value_changed(f) for f in CLASSIFICATION_FIELDS)
		# read-only fields can still be sent by a client, so the stored names are always put back
		self.prepared_by = frappe.session.user if is_changed else before.prepared_by or before.owner
		if self.status == "Approved" and not was_approved:
			self.check_approver()
			check_second_person(self.company, self.prepared_by)
			self.approved_by, self.approved_on = frappe.session.user, now_datetime()
		elif was_approved and is_changed:
			# an approval covers one exact classification
			self.status = "Suggested"
		elif was_approved:
			self.approved_by, self.approved_on = before.approved_by, before.approved_on
		if self.status != "Approved":
			self.approved_by = self.approved_on = None

	def check_approver(self):
		if not APPROVER_ROLES & set(frappe.get_roles()):
			frappe.throw(_("Only an IFRS 18 Reviewer can approve account mappings"), frappe.PermissionError)
