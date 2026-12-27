# Copyright (c) 2026, ifrs18 contributors
# License: GNU General Public License v3. See license.txt

import frappe
from frappe.utils import now_datetime


def before_tests():
	"""Complete the setup wizard once, so that a fresh test site has a company and a fiscal year."""
	if frappe.get_all("Company", limit=1):
		return
	from frappe.desk.page.setup_wizard.setup_wizard import setup_complete

	year = now_datetime().year
	setup_complete(
		{
			"currency": "SAR",
			"full_name": "Test User",
			"company_name": "IFRS Test Group",
			"timezone": "Asia/Riyadh",
			"company_abbr": "ITG",
			"industry": "Manufacturing",
			"country": "Saudi Arabia",
			"fy_start_date": f"{year}-01-01",
			"fy_end_date": f"{year}-12-31",
			"language": "english",
			"company_tagline": "Testing",
			"email": "test@example.com",
			"password": "test",
			"chart_of_accounts": "Standard",
		}
	)
	frappe.db.commit()  # nosemgrep: frappe-manual-commit -- test site bootstrap only
