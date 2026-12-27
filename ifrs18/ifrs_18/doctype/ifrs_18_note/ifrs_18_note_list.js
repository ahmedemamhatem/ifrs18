// Copyright (c) 2026, ifrs18 contributors
// License: GNU General Public License v3. See license.txt

frappe.listview_settings["IFRS 18 Note"] = {
	onload(listview) {
		if (!frappe.model.can_create("IFRS 18 Note")) return;
		listview.page.add_inner_button(__("Draft Notes"), () => {
			const year = ifrs18.get_current_year();
			frappe.prompt(
				[
					{
						fieldname: "company",
						label: __("Company"),
						fieldtype: "Link",
						options: "Company",
						default: frappe.defaults.get_user_default("Company"),
						reqd: 1,
					},
					{ fieldname: "from_date", label: __("From Date"), fieldtype: "Date", default: year.from_date, reqd: 1 },
					{ fieldname: "to_date", label: __("To Date"), fieldtype: "Date", default: year.to_date, reqd: 1 },
				],
				(values) =>
					frappe
						.call({ method: "ifrs18.api.draft_notes", args: values, freeze: true })
						.then(({ message }) => {
							frappe.show_alert({
								message: __("{0} notes drafted, {1} kept.", [message.created.length, message.kept]),
								indicator: "green",
							});
							listview.refresh();
						}),
				__("Draft Notes"),
				__("Draft")
			);
		});
	},
};
