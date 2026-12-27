// Copyright (c) 2026, ifrs18 contributors
// License: GNU General Public License v3. See license.txt

frappe.listview_settings["IFRS 18 Company Profile"] = {
	onload(listview) {
		if (!frappe.model.can_create("IFRS 18 Company Profile")) return;
		listview.page.add_inner_button(__("Guided Setup"), () =>
			frappe.prompt(
				{
					fieldname: "company",
					label: __("Company"),
					fieldtype: "Link",
					options: "Company",
					default: frappe.defaults.get_user_default("Company"),
					reqd: 1,
				},
				({ company }) =>
					ifrs18.guided_setup(company, (name) =>
						frappe.set_route("Form", "IFRS 18 Company Profile", name)
					),
				__("Guided Setup"),
				__("Next")
			)
		);
	},
};
