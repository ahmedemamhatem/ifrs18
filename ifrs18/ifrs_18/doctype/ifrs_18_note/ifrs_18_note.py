# Copyright (c) 2026, ifrs18 contributors
# License: GNU General Public License v3. See license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate, strip_html

from ifrs18.approval import check_submitter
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
		check_submitter(self)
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

		# the browser sends its own copy of the document, so work on the stored one
		doc = frappe.get_doc(self.doctype, self.name)
		doc.check_permission("write")
		check_company(doc.company)
		check_report_permission("IFRS 18 Compliance Check")
		if doc.docstatus:
			frappe.throw(_("Only a draft can be rewritten"))
		text = write_note(doc.note_type, note_figures(doc.company, doc.from_date, doc.to_date)[1])
		doc.text_en, doc.text_ar = text["en"], text["ar"]
		doc.save()
		self.reload()
