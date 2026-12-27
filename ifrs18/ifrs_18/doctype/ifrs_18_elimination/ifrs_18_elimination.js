// Copyright (c) 2026, ifrs18 contributors
// License: GNU General Public License v3. See license.txt

frappe.ui.form.on("IFRS 18 Elimination", {
	setup(frm) {
		frm.set_query("company", () => ({ filters: { is_group: 1 } }));
		frm.set_query("line_item", "items", () => ({
			filters: { statement: ["in", ["Profit or Loss", "Financial Position"]] },
		}));
	},
	async onload(frm) {
		// the user's default company is filled in even when it is not a group
		const company = frm.is_new() && frm.doc.company;
		if (!company) return;
		const { message } = await frappe.db.get_value("Company", company, "is_group");
		if (!message?.is_group && frm.doc.company === company) await frm.set_value("company", "");
	},
});
