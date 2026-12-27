# Copyright (c) 2026, ifrs18 contributors
# License: GNU General Public License v3. See license.txt

import frappe

from ifrs18.engine.core import load_standard_lines

ROLES = ("IFRS 18 Manager", "IFRS 18 Reviewer")
LINE = "IFRS 18 Line Item"
# users may rename and reorder standard lines, so an upgrade never overwrites these
USER_FIELDS = ("label", "label_ar", "sequence")


def before_install():
	for role in ROLES:
		if not frappe.db.exists("Role", role):
			frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert(
				ignore_permissions=True
			)


def after_install():
	sync_lines()


def after_migrate():
	sync_lines()


def sync_lines():
	"""Create missing standard lines and refresh their technical fields. Safe to run repeatedly."""
	frappe.flags.in_ifrs18_seed = True
	try:
		for line in load_standard_lines():
			values = {**line, "is_standard": 1}
			if frappe.db.exists(LINE, line["code"]):
				doc = frappe.get_doc(LINE, line["code"])
				values = {k: v for k, v in values.items() if k not in USER_FIELDS}
				if all((doc.get(k) or None) == (v or None) for k, v in values.items()):
					continue
				doc.update(values)
				doc.flags.ignore_links = True
				doc.save(ignore_permissions=True)
			else:
				doc = frappe.get_doc({"doctype": LINE, **values})
				# lines refer to each other, so links are complete only after the loop
				doc.flags.ignore_links = True
				doc.insert(ignore_permissions=True)
	finally:
		frappe.flags.in_ifrs18_seed = False


def delete_company_setup(doc, method=None):
	"""Remove the setup of a deleted company. Submitted documents still block the deletion."""
	frappe.flags.in_ifrs18_company_delete = True
	try:
		for doctype in ("IFRS 18 Account Mapping", "IFRS 18 Function Rule", "IFRS 18 Company Profile"):
			for name in frappe.get_all(
				doctype, filters={"company": doc.name}, pluck="name", order_by="name asc"
			):
				frappe.delete_doc(doctype, name, ignore_permissions=True, force=True)
	finally:
		frappe.flags.in_ifrs18_company_delete = False
