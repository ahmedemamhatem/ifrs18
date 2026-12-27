// Copyright (c) 2026, ifrs18 contributors
// License: GNU General Public License v3. See license.txt

frappe.ui.form.on("IFRS 18 Company Profile", {
	refresh(frm) {
		if (!frm.doc.company || !frm.perm[0]?.write) return;
		frm.add_custom_button(__("Guided Setup"), () =>
			ifrs18.guided_setup(frm.doc.company, (name) =>
				frm.is_new() ? frappe.set_route("Form", "IFRS 18 Company Profile", name) : frm.reload_doc()
			)
		);
	},
});
