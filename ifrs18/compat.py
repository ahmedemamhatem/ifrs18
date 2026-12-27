# Copyright (c) 2026, ifrs18 contributors
# License: GNU General Public License v3. See license.txt

"""The only place that knows about differences between Frappe and ERPNext versions."""

import frappe

MAJOR = int(str(frappe.__version__).split(".", 1)[0])


def desk_route(path):
	"""v16 serves the desk under /desk, v15 under /app."""
	return f"/{'desk' if MAJOR >= 16 else 'app'}/{path}"


def has_account_category():
	"""ERPNext v16 added Account Category, which is a useful hint for suggestions."""
	return frappe.get_meta("Account").has_field("account_category")


def get_test_case():
	try:
		from frappe.tests import IntegrationTestCase

		return IntegrationTestCase
	except ImportError:
		from frappe.tests.utils import FrappeTestCase

		return FrappeTestCase
