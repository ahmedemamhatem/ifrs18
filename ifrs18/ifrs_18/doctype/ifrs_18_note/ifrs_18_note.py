# Copyright (c) 2026, ifrs18 contributors
# License: GNU General Public License v3. See license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate, strip_html

from ifrs18.engine.notes import has_open_parts


class IFRS18Note(Document):
	def validate(self):
		if getdate(self.from_date) > getdate(self.to_date):
			frappe.throw(_("From Date must be on or before To Date"))
		other = frappe.db.exists(
			"IFRS 18 Note",
			{
				"company": self.company,
				"note_type": self.note_type,
				"from_date": self.from_date,
				"to_date": self.to_date,
				"docstatus": ["<", 2],
				"name": ["!=", self.name or ""],
			},
		)
		if other:
			frappe.throw(_("This note already exists for the period: {0}").format(other))

	def before_submit(self):
		if not strip_html(f"{self.text_en or ''}{self.text_ar or ''}").strip():
			frappe.throw(_("Write the note before you submit it"))
		if has_open_parts(self.text_en, self.text_ar):
			frappe.throw(_("Complete the parts marked [[ ]] before you submit the note"))

	@frappe.whitelist()
	def rewrite(self) -> None:
		"""Replace the text with a new draft from the current figures."""
		from ifrs18.api import check_report_permission
		from ifrs18.engine.gl import check_company
		from ifrs18.engine.review import note_figures, write_note

		self.check_permission("write")
		check_company(self.company)
		check_report_permission("IFRS 18 Compliance Check")
		if self.docstatus:
			frappe.throw(_("Only a draft can be rewritten"))
		text = write_note(self.note_type, note_figures(self.company, self.from_date, self.to_date)[1])
		self.text_en, self.text_ar = text["en"], text["ar"]
		self.save()
