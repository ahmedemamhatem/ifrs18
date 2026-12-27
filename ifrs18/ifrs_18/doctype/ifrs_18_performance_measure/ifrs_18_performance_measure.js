// Copyright (c) 2026, ifrs18 contributors
// License: GNU General Public License v3. See license.txt

frappe.ui.form.on("IFRS 18 Performance Measure", {
	setup(frm) {
		frm.set_query("account", "items", () => ({
			filters: { company: frm.doc.company, root_type: ["in", ["Income", "Expense"]], is_group: 0 },
		}));
		frm.set_query("line_item", "items", () => ({ filters: { statement: "Profit or Loss" } }));
	},
});
