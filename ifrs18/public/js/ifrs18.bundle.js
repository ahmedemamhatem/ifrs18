// Copyright (c) 2026, ifrs18 contributors
// License: GNU General Public License v3. See license.txt

frappe.provide("ifrs18");

/** Shared definition of every IFRS 18 report, so filters and drill-down behave the same everywhere. */
ifrs18.get_report = function (config = {}) {
	const settings = { accounts: true, comparatives: true, ...config };
	const year = ifrs18.get_current_year();
	const filters = [
		{
			fieldname: "company",
			label: __("Company"),
			fieldtype: "Link",
			options: "Company",
			default: frappe.defaults.get_user_default("Company"),
			reqd: 1,
			get_query: () => (settings.group ? { filters: { is_group: 1 } } : {}),
		},
		{ fieldname: "from_date", label: __("From Date"), fieldtype: "Date", default: year.from_date, reqd: 1 },
		{ fieldname: "to_date", label: __("To Date"), fieldtype: "Date", default: year.to_date, reqd: 1 },
	];
	if (settings.periodicity) {
		filters.push({
			fieldname: "periodicity",
			label: __("Columns"),
			fieldtype: "Select",
			options: ["Whole Period", "Yearly", "Half-Yearly", "Quarterly", "Monthly"].map((value) => ({
				value,
				label: __(value),
			})),
			default: "Whole Period",
			reqd: 1,
		});
	}
	if (settings.comparatives) {
		filters.push({
			fieldname: "comparatives",
			label: __("Comparative Years"),
			fieldtype: "Select",
			options: ["0", "1", "2", "3", "4"],
			default: "1",
		});
	}
	filters.push({
		fieldname: "finance_book",
		label: __("Finance Book"),
		fieldtype: "Link",
		options: "Finance Book",
	});
	if (settings.dimensions) {
		for (const [fieldname, doctype] of [
			["cost_center", "Cost Center"],
			["project", "Project"],
		]) {
			filters.push({
				fieldname,
				label: __(doctype),
				fieldtype: "MultiSelectList",
				options: doctype,
				get_data: (text) =>
					frappe.db.get_link_options(doctype, text, {
						company: frappe.query_report.get_filter_value("company"),
					}),
			});
		}
	}
	const checks = [["include_default_book_entries", __("Include Default Book Entries"), 1]];
	if (settings.options?.includes("gross_profit")) {
		checks.push(["show_gross_profit", __("Show Gross Profit"), 1]);
	}
	if (settings.options?.includes("opdai")) {
		checks.push(["show_opdai", __("Show Profit Before Depreciation"), 0]);
	}
	if (settings.accounts) {
		checks.push(["show_accounts", __("Show Accounts"), 1], ["show_zero_values", __("Show Zero Values"), 0]);
	}
	checks.push(["include_suggested", __("Use Unapproved Mappings"), 1]);
	for (const [fieldname, label, value] of checks) {
		filters.push({ fieldname, label, fieldtype: "Check", default: value });
	}

	return {
		filters,
		tree: !settings.plain,
		name_field: "label",
		initial_depth: 2,
		formatter: ifrs18.format_cell,
		onload(report) {
			report.page.add_inner_button(__("Export Full Pack"), () => ifrs18.export_pack(report));
		},
	};
};

ifrs18.get_current_year = function () {
	const today = frappe.datetime.get_today();
	const year = erpnext.utils.get_fiscal_year?.(today, true);
	return Array.isArray(year) && year[1]
		? { from_date: year[1], to_date: year[2] }
		: { from_date: frappe.datetime.year_start(), to_date: frappe.datetime.year_end() };
};

ifrs18.format_cell = function (value, row, column, data, default_formatter) {
	if (!data) return default_formatter(value, row, column, data);
	if (column.fieldname === "severity") {
		const colour = { High: "red", Medium: "orange", Low: "blue" }[data.level] || "gray";
		return `<span class="indicator-pill ${colour}">${frappe.utils.escape_html(value || "")}</span>`;
	}
	if (column.fieldname === "label") {
		column = { ...column, is_tree: true };
		value = frappe.utils.escape_html(value || "");
		if (data.account) {
			// the account is read from the data attribute, never placed inside a script
			const account = frappe.utils.escape_html(data.account);
			return `<a class="ifrs18-ledger" data-account="${account}">${value}</a>`;
		}
	} else {
		if (value === null || value === undefined) return "";
		value = default_formatter(value, row, column, data);
	}
	if (data.bold) value = `<b>${value}</b>`;
	if (data.italic) value = `<i>${value}</i>`;
	if (data.code && /UNMAPPED|BS_UNM_/.test(data.code)) value = `<span class="text-danger">${value}</span>`;
	return value;
};

ifrs18.open_ledger = function (account) {
	const row = (frappe.query_report.data || []).find((entry) => entry.account === account) || {};
	const filters = frappe.query_report.get_filter_values();
	const options = {
		account: [account],
		company: filters.company,
		from_date: row.from_date || filters.from_date,
		to_date: row.to_date || filters.to_date,
	};
	for (const fieldname of ["cost_center", "project", "finance_book"]) {
		if (filters[fieldname]?.length) options[fieldname] = filters[fieldname];
	}
	frappe.db.get_value("Account", account, "company").then(({ message }) => {
		// in a consolidated statement the account belongs to a subsidiary
		if (message?.company) options.company = message.company;
		frappe.route_options = options;
		frappe.set_route("query-report", "General Ledger");
	});
};

$(document).on("click", "a.ifrs18-ledger", function (event) {
	event.preventDefault();
	ifrs18.open_ledger($(this).attr("data-account"));
});

ifrs18.export_pack = function (report) {
	const filters = report.get_values();
	if (!filters?.company) return;
	open_url_post("/api/method/ifrs18.api.export_pack", {
		company: filters.company,
		from_date: filters.from_date,
		to_date: filters.to_date,
		comparatives: filters.comparatives || 0,
		finance_book: filters.finance_book || "",
	});
};
