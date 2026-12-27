import frappe

app_name = "ifrs18"
app_title = "IFRS 18"
app_publisher = "ifrs18 contributors"
app_description = "IFRS 18 financial statements, notes and transition reconciliation for ERPNext"
app_email = "support@example.com"
app_license = "gpl-3.0"
app_logo_url = "/assets/ifrs18/images/ifrs18-logo.svg"
required_apps = ["erpnext"]

# v16 serves the desk under /desk, v15 under /app. Hooks load before a site exists, so nothing here may
# touch the database.
app_home = "/desk/ifrs-18" if int(frappe.__version__.split(".")[0]) >= 16 else "/app/ifrs-18"

add_to_apps_screen = [
	{
		"name": app_name,
		"logo": app_logo_url,
		"title": app_title,
		"route": app_home,
		"has_permission": "ifrs18.api.check_app_permission",
	}
]

app_include_js = ["ifrs18.bundle.js"]

before_install = "ifrs18.install.before_install"
after_install = "ifrs18.install.after_install"
after_migrate = ["ifrs18.install.after_migrate"]
before_tests = "ifrs18.tests.setup.before_tests"
after_uninstall = "ifrs18.uninstall.after_uninstall"

WHOLE_COMPANY_DOCTYPES = ("IFRS 18 Statement Snapshot", "IFRS 18 Note", "IFRS 18 Elimination")
has_permission = dict.fromkeys(WHOLE_COMPANY_DOCTYPES, "ifrs18.approval.has_permission")
permission_query_conditions = dict.fromkeys(WHOLE_COMPANY_DOCTYPES, "ifrs18.approval.query_conditions")

doc_events = {
	"Company": {"on_trash": "ifrs18.install.delete_company_setup"},
}
ignore_links_on_delete = [
	"IFRS 18 Company Profile",
	"IFRS 18 Account Mapping",
	"IFRS 18 Function Rule",
]

scheduler_events = {
	"weekly_long": [
		"ifrs18.ifrs_18.doctype.ifrs_18_statement_snapshot.ifrs_18_statement_snapshot.check_recent_snapshots"
	],
}
export_python_type_annotations = True
require_type_annotated_api_methods = True
