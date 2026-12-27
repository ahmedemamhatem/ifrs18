// Copyright (c) 2026, ifrs18 contributors
// License: GNU General Public License v3. See license.txt

frappe.ui.form.on("IFRS 18 Note", {
	refresh(frm) {
		if (frm.doc.docstatus !== 0) return;
		if ((frm.doc.text_en || "").includes("[[") || (frm.doc.text_ar || "").includes("[[")) {
			frm.set_intro(__("Complete the parts marked [[ ]] in both languages, then submit."), "orange");
		}
		if (frm.is_new() || !frm.perm[0]?.write) return;
		frm.add_custom_button(__("Rewrite From Figures"), () =>
			frappe.confirm(__("Replace the text in both languages? Your changes to it are lost."), () =>
				frm.call({ method: "rewrite", doc: frm.doc, freeze: true }).then(() => frm.reload_doc())
			)
		);
	},
});
