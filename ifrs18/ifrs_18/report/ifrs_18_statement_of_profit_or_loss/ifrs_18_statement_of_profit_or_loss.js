// Copyright (c) 2026, ifrs18 contributors
// License: GNU General Public License v3. See license.txt

frappe.query_reports["IFRS 18 Statement of Profit or Loss"] = ifrs18.get_report({ dimensions: true, periodicity: true, options: ["gross_profit", "opdai"] });

erpnext.utils.add_dimensions("IFRS 18 Statement of Profit or Loss", 7);
