// Copyright (c) 2026, ifrs18 contributors
// License: GNU General Public License v3. See license.txt

frappe.query_reports["IFRS 18 Operating Expenses by Nature"] = ifrs18.get_report({ dimensions: true, accounts: false });

erpnext.utils.add_dimensions("IFRS 18 Operating Expenses by Nature", 7);
