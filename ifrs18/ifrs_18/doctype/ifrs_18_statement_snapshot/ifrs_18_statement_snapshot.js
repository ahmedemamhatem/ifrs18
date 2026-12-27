// Copyright (c) 2026, ifrs18 contributors
// License: GNU General Public License v3. See license.txt

frappe.ui.form.on("IFRS 18 Statement Snapshot", {
	refresh(frm) {
		render(frm);
		if (frm.doc.docstatus !== 1) return;
		frm.add_custom_button(__("Compare With Ledger"), () =>
			frm.call({ method: "check_ledger", doc: frm.doc, freeze: true }).then(() => frm.reload_doc())
		);
	},
});

function render(frm) {
	const wrapper = frm.get_field("statement_html").$wrapper.empty();
	if (!frm.doc.content) {
		wrapper.append($("<p class='text-muted'>").text(__("The statement is stored when you submit.")));
		return;
	}
	const { columns, data } = JSON.parse(frm.doc.content);
	const table = $("<table class='table table-bordered'>").appendTo(wrapper);
	const head = $("<tr>").appendTo($("<thead>").appendTo(table));
	columns.forEach((column) => head.append($("<th>").text(column.label)));
	const body = $("<tbody>").appendTo(table);
	for (const row of data) {
		const line = $("<tr>").appendTo(body).css("font-weight", row.bold ? "bold" : "normal");
		columns.forEach((column, index) => {
			const value = row[column.fieldname];
			const is_amount = column.fieldtype === "Currency";
			const text = is_amount && !is_null(value) ? format_number(value, null, 2) : value || "";
			const cell = $("<td>").text(text).appendTo(line);
			if (is_amount) cell.addClass("text-right");
			if (!index) cell.css("padding-inline-start", `${8 + cint(row.indent) * 16}px`);
		});
	}
}
