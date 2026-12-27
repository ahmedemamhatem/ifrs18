// Copyright (c) 2026, ifrs18 contributors
// License: GNU General Public License v3. See license.txt

frappe.query_reports["IFRS 18 Intercompany Matching"] = ifrs18.get_report({ group: true, accounts: false, comparatives: false, plain: true, eliminations: true });
