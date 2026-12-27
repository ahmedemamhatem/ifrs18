# Copyright (c) 2026, ifrs18 contributors
# License: GNU General Public License v3. See license.txt

import hashlib
import json

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate, now_datetime

from ifrs18.approval import check_not_restricted, check_submitter


class IFRS18StatementSnapshot(Document):
	def validate(self):
		if getdate(self.from_date) > getdate(self.to_date):
			frappe.throw(_("From Date must be on or before To Date"))

	def before_submit(self):
		from ifrs18.engine.gl import get_unapproved_accounts

		check_submitter(self)
		pending = get_unapproved_accounts(self.company)
		if pending:
			frappe.throw(
				_("{0} accounts have no approved mapping. Approve them before freezing a statement.").format(
					len(pending)
				)
			)
		content = self.build_content()
		self.content, self.content_hash = content, get_hash(content)
		self.status, self.last_checked = "Matches Ledger", now_datetime()

	def on_cancel(self):
		self.db_set("status", "Draft")

	def build_content(self):
		from ifrs18.engine.reports import run

		check_not_restricted()
		result = run(
			self.report,
			{
				"company": self.company,
				"from_date": str(self.from_date),
				"to_date": str(self.to_date),
				"comparatives": self.comparatives,
				"finance_book": self.finance_book,
				"include_suggested": 0,
			},
		)
		# labels depend on the reader's language, so the fingerprint uses codes and rounded amounts
		return json.dumps(
			{"columns": result["columns"], "data": result["data"]},
			ensure_ascii=False,
			sort_keys=True,
			default=str,
		)

	@frappe.whitelist()
	def check_ledger(self) -> str:
		"""Compare the frozen statement with the ledger as it is now."""
		# the browser sends its own copy of the document, so the stored fingerprint must decide
		doc = frappe.get_doc(self.doctype, self.name)
		doc.check_permission("read")
		if doc.docstatus != 1:
			frappe.throw(_("Submit the snapshot first"))
		return doc.refresh_status()

	def refresh_status(self):
		matches = get_hash(self.build_content()) == self.content_hash
		status = "Matches Ledger" if matches else "Ledger Changed"
		self.db_set({"status": status, "last_checked": now_datetime()})
		return status


def get_hash(content):
	"""Fingerprint of codes and amounts only."""
	parsed = json.loads(content)
	numeric = {c["fieldname"] for c in parsed["columns"] if c.get("fieldtype") == "Currency"}
	essence = []
	for row in parsed["data"]:
		amounts = {k: f"{float(v or 0) + 0.0:.2f}" for k, v in row.items() if k in numeric}
		amounts = {k: "0.00" if v == "-0.00" else v for k, v in amounts.items()}
		essence.append([row.get("code"), row.get("account"), sorted(amounts.items())])
	return hashlib.sha256(json.dumps(essence, sort_keys=True).encode()).hexdigest()


def check_recent_snapshots():
	"""Weekly job: flag issued statements whose ledger has been changed since."""
	names = frappe.get_all(
		"IFRS 18 Statement Snapshot",
		filters={"docstatus": 1, "status": "Matches Ledger"},
		pluck="name",
		order_by="last_checked asc",
		limit=20,
	)
	for name in names:
		try:
			frappe.get_doc("IFRS 18 Statement Snapshot", name).refresh_status()
		except Exception:
			frappe.log_error(title=f"IFRS 18 snapshot check failed: {name}")
