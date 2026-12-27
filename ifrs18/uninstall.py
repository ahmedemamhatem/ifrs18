# Copyright (c) 2026, ifrs18 contributors
# License: GNU General Public License v3. See license.txt

import frappe

from ifrs18.install import ROLES


def after_uninstall():
	"""Frappe removes the module's DocTypes and reports. Roles have no module, so remove them here."""
	# Frappe also calls this hook for "uninstall-app --dry-run", when nothing may be deleted
	if frappe.db.exists("DocType", "IFRS 18 Line Item"):
		return
	for role in ROLES:
		if frappe.db.exists("Role", role):
			frappe.db.delete("Has Role", {"role": role})
			frappe.db.delete("Custom DocPerm", {"role": role})
			frappe.delete_doc("Role", role, ignore_permissions=True, force=True, ignore_missing=True)
	for name in frappe.get_all(
		"Desktop Icon", filters={"label": "IFRS 18"}, pluck="name", order_by="name asc"
	):
		frappe.delete_doc("Desktop Icon", name, ignore_permissions=True, force=True)
	# Frappe commits before it calls this hook, not after it, so the roles could come back
	frappe.db.commit()  # nosemgrep: frappe-manual-commit -- last step of uninstall, outside any request
