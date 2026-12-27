// Copyright (c) 2026, ifrs18 contributors
// License: GNU General Public License v3. See license.txt

frappe.ui.form.on("IFRS 18 Account Mapping", {
	setup(frm) {
		frm.set_query("account", () => ({ filters: { company: frm.doc.company } }));
		frm.set_query("line_item", () => ({
			filters: {
				statement: ["Income", "Expense"].includes(frm.doc.root_type)
					? "Profit or Loss"
					: "Financial Position",
			},
		}));
		frm.set_query("cash_flow_line", () => ({ filters: { statement: "Cash Flows" } }));
		frm.set_query("oci_line", () => ({ filters: { statement: "Other Comprehensive Income" } }));
	},
	refresh(frm) {
		const can_approve = frappe.user.has_role(["IFRS 18 Reviewer", "System Manager"]);
		if (frm.is_new() || frm.is_dirty() || frm.doc.status === "Approved" || !can_approve) return;
		frm.add_custom_button(__("Approve"), () =>
			frappe
				.call({ method: "ifrs18.api.approve_mappings", args: { names: [frm.doc.name] } })
				.then(() => frm.reload_doc())
		).addClass("btn-primary");
	},
});
