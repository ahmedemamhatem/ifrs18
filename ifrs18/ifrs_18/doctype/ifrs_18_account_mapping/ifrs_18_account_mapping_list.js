// Copyright (c) 2026, ifrs18 contributors
// License: GNU General Public License v3. See license.txt

frappe.listview_settings["IFRS 18 Account Mapping"] = {
	add_fields: ["status", "confidence"],
	get_indicator(doc) {
		const colour = doc.status === "Approved" ? "green" : doc.confidence >= 70 ? "orange" : "red";
		return [__(doc.status), colour, `status,=,${doc.status}`];
	},
	onload(listview) {
		if (frappe.model.can_create("IFRS 18 Account Mapping")) {
			listview.page.add_inner_button(__("Suggest Mappings"), () => suggest(listview));
		}
		if (frappe.user.has_role(["IFRS 18 Reviewer", "System Manager"])) {
			listview.page.add_actions_menu_item(__("Approve"), () => approve(listview));
		}
	},
};

function suggest(listview) {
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
			{
				fieldname: "refresh",
				label: __("Replace Existing Suggestions"),
				fieldtype: "Check",
				description: __("Approved mappings are never changed."),
			},
		],
		(values) =>
			frappe
				.call({ method: "ifrs18.api.suggest_mappings", args: values, freeze: true })
				.then(({ message }) => {
					frappe.show_alert({
						message: __("{0} created, {1} updated. Review and approve them.", [
							message.created,
							message.updated,
						]),
						indicator: "green",
					});
					listview.refresh();
				}),
		__("Suggest Mappings"),
		__("Suggest")
	);
}

function approve(listview) {
	const names = listview.get_checked_items(true);
	if (!names.length) return;
	frappe.confirm(__("Approve {0} mappings?", [names.length]), () =>
		frappe
			.call({ method: "ifrs18.api.approve_mappings", args: { names }, freeze: true })
			.then(({ message }) => {
				frappe.show_alert({ message: __("{0} approved", [message]), indicator: "green" });
				listview.clear_checked_items();
				listview.refresh();
			})
	);
}
