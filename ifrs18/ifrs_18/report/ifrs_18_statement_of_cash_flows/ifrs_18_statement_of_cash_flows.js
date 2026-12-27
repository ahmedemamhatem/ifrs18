// Copyright (c) 2026, ifrs18 contributors
// License: GNU General Public License v3. See license.txt

frappe.query_reports["IFRS 18 Statement of Cash Flows"] = ifrs18.get_report({ periodicity: true });
