// Copyright (c) 2026, ifrs18 contributors
// License: GNU General Public License v3. See license.txt

frappe.ui.form.on("IFRS 18 Function Rule", {
	setup(frm) {
		frm.set_query("account", () => ({
			filters: { company: frm.doc.company, root_type: "Expense", is_group: 0 },
		}));
		frm.set_query("cost_center", () => ({ filters: { company: frm.doc.company } }));
	},
});
