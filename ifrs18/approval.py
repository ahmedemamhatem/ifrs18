# Copyright (c) 2026, ifrs18 contributors
# License: GNU General Public License v3. See license.txt

"""Who may see whole-company figures, and who may approve."""

import re

import frappe
from frappe import _
from frappe.desk.reportview import build_match_conditions

GL_FIELD = re.compile(r"`?tabGL Entry`?\.`?(\w+)`?")


def is_restricted(user=None):
	"""True when user permissions hide part of a company's ledger, for example by cost center."""
	user = user or frappe.session.user
	if user == "Administrator":
		return False
	if not frappe.has_permission("GL Entry", "read", user=user):
		return True
	match = build_match_conditions("GL Entry", user=user)
	# a limit to certain companies is fine, because every document here belongs to one company
	return bool(match) and set(GL_FIELD.findall(match)) != {"company"}


def check_not_restricted():
	if is_restricted():
		frappe.throw(
			_("You can see only part of the ledger. This needs access to the whole company."),
			frappe.PermissionError,
		)


def has_permission(doc, ptype=None, user=None):
	"""Snapshots, notes and eliminations hold whole-company figures."""
	return not is_restricted(user)


def query_conditions(user=None):
	return "1=0" if is_restricted(user) else ""


def check_second_person(company, *people):
	"""Stop people from approving their own work, when the company profile asks for that."""
	if frappe.session.user in people and frappe.db.get_value(
		"IFRS 18 Company Profile", company, "separate_approver"
	):
		frappe.throw(
			_("You prepared this. The company profile requires another person to approve it."),
			frappe.PermissionError,
		)


def check_submitter(doc):
	# the stored names count, not the copy that the browser sent
	stored = frappe.db.get_value(doc.doctype, doc.name, ["owner", "modified_by"]) or (doc.owner,)
	check_second_person(doc.company, *stored)
