// Copyright (c) 2026, ifrs18 contributors
// License: GNU General Public License v3. See license.txt

frappe.query_reports["IFRS 18 Compliance Check"] = ifrs18.get_report({ accounts: false, comparatives: false, plain: true });
