// Copyright (c) 2026, ifrs18 contributors
// License: GNU General Public License v3. See license.txt

frappe.ui.form.on("IFRS 18 Reclassification", {
	setup(frm) {
		const statements = ["Profit or Loss", "Financial Position", "Cash Flows"];
		frm.set_query("from_line", "items", () => ({ filters: { statement: ["in", statements] } }));
		frm.set_query("to_line", "items", (doc, cdt, cdn) => {
			// the server checks that both lines belong to the same statement
			const prefix = (locals[cdt][cdn].from_line || "").split("_")[0];
			const statement = { BS: "Financial Position", EQ: "Financial Position", CF: "Cash Flows" }[prefix];
			return { filters: { statement: statement || ["in", statements] } };
		});
	},
});
