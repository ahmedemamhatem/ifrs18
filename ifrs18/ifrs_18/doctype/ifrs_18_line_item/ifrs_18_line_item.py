# Copyright (c) 2026, ifrs18 contributors
# License: GNU General Public License v3. See license.txt

import frappe
from frappe import _
from frappe.model.document import Document

STANDARD_EDITABLE = {"label", "label_ar", "sequence"}
CATEGORY_BY_STATEMENT = {
	"Profit or Loss": ("Operating", "Investing", "Financing", "Income Taxes", "Discontinued Operations"),
	"Other Comprehensive Income": (
		"Not Reclassified to Profit or Loss",
		"May Be Reclassified to Profit or Loss",
	),
	"Financial Position": (
		"Non-current Assets",
		"Current Assets",
		"Equity",
		"Non-current Liabilities",
		"Current Liabilities",
	),
	"Cash Flows": (
		"Adjustments",
		"Working Capital",
		"Other Operating",
		"Investing",
		"Financing",
		"Exchange Effect",
	),
}


class IFRS18LineItem(Document):
	def validate(self):
		if self.category not in CATEGORY_BY_STATEMENT[self.statement]:
			frappe.throw(_("Category {0} does not belong to {1}").format(_(self.category), _(self.statement)))
		self.validate_standard()
		for field in ("cash_flow_line", "cash_flow_adjustment"):
			target = self.get(field)
			if target and not frappe.flags.in_ifrs18_seed:
				if frappe.db.get_value("IFRS 18 Line Item", target, "statement") != "Cash Flows":
					frappe.throw(_("{0} must be a cash flow line").format(_(self.meta.get_label(field))))

	def validate_standard(self):
		if frappe.flags.in_ifrs18_seed:
			return
		if self.is_new():
			self.is_standard = 0
			return
		before = self.get_doc_before_save()
		if before and before.is_standard:
			for df in self.meta.fields:
				if df.fieldname not in STANDARD_EDITABLE and self.has_value_changed(df.fieldname):
					frappe.throw(
						_("{0} of a standard line cannot be changed. Create your own line instead.").format(
							_(df.label or df.fieldname)
						)
					)

	def on_trash(self):
		if self.is_standard and not frappe.flags.in_uninstall:
			frappe.throw(_("Standard lines cannot be deleted"))
