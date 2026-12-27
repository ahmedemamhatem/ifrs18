// Copyright (c) 2026, ifrs18 contributors
// License: GNU General Public License v3. See license.txt

frappe.ui.form.on("IFRS 18 Elimination", {
	setup(frm) {
		frm.set_query("company", () => ({ filters: { is_group: 1 } }));
		frm.set_query("line_item", "items", () => ({
			filters: { statement: ["in", ["Profit or Loss", "Financial Position"]] },
		}));
	},
});
