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
	if (settings.movements) {
		filters.push(
			{ fieldname: "threshold", label: __("Change in Percent"), fieldtype: "Percent", default: 25 },
			{
				fieldname: "minimum_amount",
				label: __("Ignore Changes Below"),
				fieldtype: "Float",
				description: __("Leave empty for 0.5% of the largest line."),
			}
		);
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
			if (settings.eliminations && frappe.model.can_create("IFRS 18 Elimination")) {
				report.page.add_inner_button(__("Draft Eliminations"), () => ifrs18.draft_eliminations(report));
			}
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
		const colours = {
			High: "red",
			Medium: "orange",
			Low: "blue",
			Fail: "red",
			"Needs Your Judgement": "orange",
			Pass: "green",
		};
		const colour = colours[data.level] || "gray";
		return `<span class="indicator-pill ${colour}">${frappe.utils.escape_html(value || "")}</span>`;
	}
	if (column.fieldname === "open") {
		if (!value) return "";
		// type and name are read from data attributes, never placed inside a script
		const [type, name, text] = [data.open_type, data.open_name, value].map(frappe.utils.escape_html);
		return `<a class="ifrs18-open" data-type="${type}" data-name="${name}">${text}</a>`;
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

ifrs18.open_target = function (type, name) {
	const company = frappe.query_report.get_filter_value("company");
	if (type === "Form") return frappe.set_route("Form", "IFRS 18 Company Profile", name);
	frappe.route_options = name === "IFRS 18 Line Item" ? {} : { company };
	if (type === "List") return frappe.set_route("List", name);
	for (const fieldname of ["from_date", "to_date"]) {
		frappe.route_options[fieldname] = frappe.query_report.get_filter_value(fieldname);
	}
	frappe.set_route("query-report", name);
};

$(document).on("click", "a.ifrs18-open", function (event) {
	event.preventDefault();
	ifrs18.open_target($(this).attr("data-type"), $(this).attr("data-name"));
});

ifrs18.draft_eliminations = function (report) {
	const { company, from_date, to_date, finance_book } = report.get_values() || {};
	if (!company) return;
	frappe.confirm(
		__("Draft eliminations for {0}? Earlier drafts for this period are replaced. Nothing is submitted.", [
			frappe.utils.escape_html(company),
		]),
		() =>
			frappe
				.call({
					method: "ifrs18.api.draft_eliminations",
					args: { company, from_date, to_date, finance_book },
					freeze: true,
				})
				.then(({ message }) => {
					const lines = [__("{0} drafts are ready to review.", [message.created.length])];
					if (message.kept.length) {
						lines.push(__("{0} submitted eliminations were kept.", [message.kept.length]));
					}
					if (message.unmatched) {
						lines.push(__("{0} rows do not match and need your attention.", [message.unmatched]));
					}
					frappe.msgprint({
						title: __("Draft Eliminations"),
						message: lines.join("<br>"),
						primary_action: {
							label: __("Open Eliminations"),
							action() {
								frappe.msg_dialog?.hide();
								frappe.route_options = { company };
								frappe.set_route("List", "IFRS 18 Elimination");
							},
						},
					});
				})
	);
};

/** Ask the setup questions, show the recommendations, and save them after the user confirms. */
ifrs18.guided_setup = function (company, on_saved) {
	frappe
		.call({ method: "ifrs18.api.get_setup_questions", args: { company }, freeze: true })
		.then(({ message }) => {
			const escape = frappe.utils.escape_html;
			const fields = message.questions.map((question) => ({
				fieldname: question.code,
				label: question.label,
				fieldtype: "Select",
				options: [{ value: "", label: "" }, ...question.options],
				default: question.answer || "",
				depends_on: question.parent ? `eval:doc.${question.parent} === "Yes"` : undefined,
				mandatory_depends_on: question.parent
					? `eval:doc.${question.parent} === "Yes"`
					: undefined,
				reqd: question.parent ? 0 : 1,
				description: escape(
					[question.hint, `IFRS 18: ${question.paragraph}`].filter(Boolean).join(" · ")
				),
			}));
			fields.push(
				{ fieldtype: "Section Break" },
				{
					fieldname: "evidence",
					label: __("Reasons for the main business activities"),
					fieldtype: "Small Text",
					default: message.evidence,
					reqd: 1,
				},
				{
					fieldname: "first_application_date",
					label: __("First Application Date"),
					fieldtype: "Date",
					default: message.first_application_date,
					reqd: 1,
				},
				{ fieldtype: "Column Break" },
				{
					fieldname: "tax_rate",
					label: __("Statutory Tax Rate"),
					fieldtype: "Percent",
					default: message.tax_rate,
				}
			);
			const dialog = new frappe.ui.Dialog({
				title: `${__("Guided Setup")}: ${escape(company)}`,
				size: "large",
				fields,
				primary_action_label: __("Show Recommendations"),
				primary_action(values) {
					const answers = {};
					for (const question of message.questions) {
						const is_asked = !question.parent || values[question.parent] === "Yes";
						if (is_asked && values[question.code]) answers[question.code] = values[question.code];
					}
					frappe
						.call({ method: "ifrs18.api.preview_setup", args: { company, answers }, freeze: true })
						.then(({ message }) => {
							dialog.hide();
							ifrs18.confirm_setup(company, answers, values, message, dialog, on_saved);
						});
				},
			});
			dialog.show();
		});
};

ifrs18.confirm_setup = function (company, answers, values, rows, questions, on_saved) {
	const dialog = new frappe.ui.Dialog({
		title: __("Recommended Policies"),
		size: "extra-large",
		fields: [{ fieldname: "table", fieldtype: "HTML" }],
		primary_action_label: __("Save to Profile"),
		primary_action() {
			frappe
				.call({
					method: "ifrs18.api.apply_setup",
					args: {
						company,
						answers,
						evidence: values.evidence,
						first_application_date: values.first_application_date,
						tax_rate: values.tax_rate,
					},
					freeze: true,
				})
				.then(({ message }) => {
					dialog.hide();
					frappe.show_alert({ message: __("Profile saved"), indicator: "green" });
					on_saved?.(message);
				});
		},
		secondary_action_label: __("Back"),
		secondary_action() {
			dialog.hide();
			questions.show();
		},
	});
	const table = $("<table class='table table-bordered'>").appendTo(dialog.get_field("table").$wrapper.empty());
	const add_row = (cells, tag) => {
		const line = $("<tr>").appendTo(table);
		cells.forEach((text) => line.append($(tag).text(text || "")));
	};
	add_row([__("Setting"), __("Recommended"), __("Current"), __("Reason"), __("Paragraph")], "<th>");
	rows.forEach((row) => add_row([row.setting, row.value, row.current, row.reason, row.paragraph], "<td>"));
	dialog.show();
};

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
