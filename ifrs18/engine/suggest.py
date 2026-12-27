# Copyright (c) 2026, ifrs18 contributors
# License: GNU General Public License v3. See license.txt

"""Mapping suggestions from account names, parents, numbers and types. Pure Python, no Frappe.

``account_type`` is only trusted when it agrees with the root type. Real charts of accounts often carry a
wrong type, for example expense accounts typed as "Bank", so a conflict lowers confidence and is reported.
Suggestions are drafts. A person approves them.
"""

import re

_ARABIC = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ة": "ه", "ى": "ي", "ؤ": "و", "ئ": "ي", "ـ": None})
_DIACRITICS = re.compile("[\u064b-\u0652]")

EXPECTED_ROOT = {
	"Bank": "Asset",
	"Cash": "Asset",
	"Receivable": "Asset",
	"Stock": "Asset",
	"Fixed Asset": "Asset",
	"Accumulated Depreciation": "Asset",
	"Capital Work in Progress": "Asset",
	"Current Asset": "Asset",
	"Payable": "Liability",
	"Current Liability": "Liability",
	"Liability": "Liability",
	"Stock Received But Not Billed": "Liability",
	"Asset Received But Not Billed": "Liability",
	"Service Received But Not Billed": "Liability",
	"Equity": "Equity",
	"Income Account": "Income",
	"Direct Income": "Income",
	"Indirect Income": "Income",
	"Cost of Goods Sold": "Expense",
	"Depreciation": "Expense",
	"Direct Expense": "Expense",
	"Indirect Expense": "Expense",
	"Expense Account": "Expense",
	"Stock Adjustment": "Expense",
	"Round Off": "Expense",
	"Expenses Included In Valuation": "Expense",
	"Expenses Included In Asset Valuation": "Expense",
}


def normalise(text):
	text = _DIACRITICS.sub("", str(text or "").lower()).translate(_ARABIC)
	return re.sub(r"\s+", " ", text).strip()


def _k(*words):
	return tuple(normalise(w) for w in words)


COS, SELL, ADMIN, RND = (
	"Cost of Sales",
	"Selling and Distribution",
	"Administrative",
	"Research and Development",
)
EMP, DEP, AMO, OTHER = "Employee Benefits", "Depreciation", "Amortisation", "Other"

# (keywords, line item, extra values). The first match wins, so specific rules come first.
EXPENSE_RULES = [
	(_k("zakat", "زكاة"), "TAX_ZAKAT", {}),
	(_k("deferred tax", "income tax", "corporate tax", "ضريبة الدخل", "ضريبة مؤجلة"), "TAX_INC", {}),
	(_k("discontinued", "عمليات متوقفة"), "DISC_OP", {}),
	(_k("lease interest", "interest on lease", "فوائد ايجار", "فوائد التزامات الايجار"), "FIN_LEASE", {}),
	(_k("unwinding", "عكس الخصم"), "FIN_OTH", {}),
	(
		_k(
			"interest",
			"finance cost",
			"murabaha",
			"tawarruq",
			"فوائد",
			"تكاليف تمويل",
			"مرابحة",
			"تورق",
			"اعباء تمويل",
		),
		"FIN_BORR",
		{},
	),
	(_k("exchange", "currency", "فروق عملة", "صرف العملة", "فروقات العملة", "فرق عملة"), "OP_FX", {}),
	(
		_k("disposal", "sale of asset", "sale of fixed", "التخلص من الاصول", "بيع اصول", "استبعاد"),
		"OP_DISP",
		{},
	),
	(_k("bad debt", "doubtful", "credit loss", "ديون معدومة", "ديون مشكوك", "خسائر ائتمانية"), "OP_ECL", {}),
	(
		_k("impairment", "انخفاض قيمة"),
		"OP_IMP",
		{"nature": "Impairment of Non-financial Assets", "function": ADMIN},
	),
	(
		_k("write down", "write-down", "obsolete", "مخزون راكد", "تخفيض المخزون", "مخزون تالف"),
		"OP_INVWD",
		{"nature": "Inventory Write-downs", "function": COS},
	),
	(
		_k("right of use dep", "right-of-use dep", "اهلاك حق الاستخدام", "استهلاك حق الاستخدام"),
		"OP_DEP",
		{"nature": DEP, "cash_flow_line": "CF_FIN_LEASE"},
	),
	(_k("amortisation", "amortization", "اطفاء"), "OP_AMO", {"nature": AMO}),
	(_k("depreciation", "اهلاك", "استهلاك"), "OP_DEP", {"nature": DEP}),
	(
		_k("research", "development cost", "ابحاث", "البحث والتطوير"),
		"OP_RND",
		{"nature": OTHER, "function": RND},
	),
	(
		_k(
			"cost of goods",
			"cost of sales",
			"تكلفة البضاعة",
			"تكلفة المبيعات",
			"تكلفة مبيعات",
			"تسوية المخزون",
			"تسوية مخزون",
			"stock adjustment",
		),
		"OP_COS",
		{"nature": "Raw Materials and Consumables", "function": COS},
	),
	(
		_k("bank charge", "bank commission", "bank fee", "عمولات بنك", "عمولة بنك", "رسوم بنك", "مصاريف بنك"),
		"OP_OTH_EXP",
		{"nature": OTHER, "function": ADMIN},
	),
	(
		_k(
			"salar",
			"wage",
			"payroll",
			"gratuity",
			"end of service",
			"employee",
			"staff",
			"medical insurance",
			"social insurance",
			"gosi",
			"رواتب",
			"راتب",
			"اجور",
			"مرتبات",
			"موظف",
			"عاملين",
			"عمالة",
			"بدل",
			"تامين صحي",
			"تامينات اجتماعية",
			"التامينات الاجتماعية",
			"مكافات",
			"اجازات",
			"نهاية الخدمة",
			"اقامات",
			"اجازة",
		),
		"OP_EMP",
		{"nature": EMP},
	),
	(
		_k(
			"marketing",
			"advert",
			"sales commission",
			"commission on sales",
			"selling",
			"sales expense",
			"freight out",
			"delivery",
			"تسويق",
			"دعاية",
			"اعلان",
			"عمولة على المبيعات",
			"عمولة المبيعات",
			"عمولات",
			"نفقات المبيعات",
			"الشحن",
			"المتجر",
		),
		"OP_SELL",
		{"nature": OTHER, "function": SELL},
	),
]
INCOME_RULES = [
	(_k("associate", "joint venture", "شركات زميلة", "شركة زميلة"), "INV_ASSOC", {}),
	(_k("dividend", "توزيعات ارباح"), "INV_DIV", {}),
	(
		_k("interest", "deposit income", "murabaha income", "فوائد", "عوائد ودائع", "ايراد ودائع"),
		"INV_CASH",
		{},
	),
	(_k("exchange", "فروق عملة", "صرف العملة"), "OP_FX", {}),
	(_k("disposal", "sale of asset", "بيع اصول", "التخلص من الاصول"), "OP_DISP", {}),
	(_k("fair value", "القيمة العادلة"), "INV_FV", {}),
	(
		_k(
			"sales",
			"revenue",
			"service",
			"discount allowed",
			"خصم مسموح",
			"مبيعات",
			"ايراد نشاط",
			"خدمة",
			"خدمات",
		),
		"OP_REV",
		{},
	),
]
ASSET_RULES = [
	(_k("goodwill", "شهرة"), "BS_GW", {}),
	(_k("right of use", "right-of-use", "حق الاستخدام", "حق استخدام"), "BS_ROU", {}),
	(_k("investment property", "عقارات استثمارية"), "BS_IP", {}),
	(_k("deferred tax", "ضريبة مؤجلة"), "BS_DTA", {}),
	(_k("associate", "joint venture", "شركات زميلة"), "BS_ASSOC", {}),
	(_k("computer software", "software licen", "برامج كمبيوتر", "برامج حاسب"), "BS_INTANG", {}),
	(
		_k(
			"computer",
			"equipment",
			"machinery",
			"vehicle",
			"furniture",
			"كمبيوتر",
			"حاسب",
			"معدات",
			"سيارات",
			"اثاث",
		),
		"BS_PPE",
		{},
	),
	(_k("intangible", "software", "برامج", "غير ملموسة"), "BS_INTANG", {}),
	(_k("biological", "حيوية"), "BS_BIO", {}),
	(_k("held for sale", "محتفظ بها للبيع"), "BS_HFS", {}),
	(_k("investment", "استثمار"), "BS_FA_NC", {}),
	(_k("vat", "input tax", "ضريبة القيمة المضافة"), "BS_TR", {}),
	(_k("inventor", "goods in transit", "samples", "المخزون", "بضاعة", "بضائع", "عينات"), "BS_INV", {}),
	(_k("advance", "receivable", "custody", "سلف", "عهد", "ذمم", "مدينون"), "BS_TR", {}),
]
LIABILITY_RULES = [
	(_k("zakat", "income tax", "زكاة", "ضريبة الدخل"), "BS_CTL", {}),
	(_k("deferred tax", "ضريبة مؤجلة"), "BS_DTL", {}),
	(_k("end of service", "gratuity", "نهاية الخدمة"), "BS_EMP", {}),
	(_k("lease", "التزامات الايجار", "التزام ايجار"), "BS_LEASE_NC", {}),
	(_k("accrued interest", "interest payable", "فوائد مستحقة"), "BS_INTP", {}),
	(_k("dividend", "توزيعات"), "BS_DIVP", {}),
	(
		_k(
			"long term loan",
			"long-term loan",
			"قروض طويلة الاجل",
			"قرض طويل الاجل",
			"تمويل طويل الاجل",
		),
		"BS_BORR_NC",
		{},
	),
	(
		_k("loan", "borrowing", "overdraft", "bank facilit", "قرض", "قروض", "تسهيلات", "سحب على المكشوف"),
		"BS_BORR_C",
		{},
	),
	(_k("provision", "مخصص"), "BS_PROV_C", {}),
	(
		_k(
			"vat",
			"gosi",
			"salaries payable",
			"accrued",
			"payable",
			"ضريبة",
			"رواتب",
			"مستحقة",
			"مستحقات",
			"واجبة الدفع",
			"تامينات",
			"دائن",
			"موردين",
		),
		"BS_TP",
		{},
	),
]
EQUITY_RULES = [
	(
		_k(
			"retained",
			"accumulated profit",
			"accumulated loss",
			"ارباح مبقاة",
			"ارباح محتجزة",
			"ارباح مرحلة",
			"الارباح المحتجزة",
			"الارباح المبقاة",
		),
		"EQ_RE",
		{},
	),
	(_k("premium", "علاوة"), "EQ_PREM", {}),
	(_k("actuarial", "remeasurement", "اكتوارية"), "EQ_OCI", {"oci_line": "OCI_ACT"}),
	(_k("revaluation", "اعادة تقييم"), "EQ_OCI", {"oci_line": "OCI_REVAL"}),
	(_k("translation", "ترجمة"), "EQ_OCI", {"oci_line": "OCI_FCTR"}),
	(_k("hedge", "تحوط"), "EQ_OCI", {"oci_line": "OCI_HEDGE"}),
	(_k("non-controlling", "minority", "غير المسيطرة"), "EQ_NCI", {}),
	(_k("reserve", "احتياطي"), "EQ_RES", {}),
	(_k("current account", "drawing", "owner", "partner", "جاري", "مسحوبات", "شريك", "شركاء"), "EQ_OWN", {}),
	(_k("dividend", "توزيعات"), "EQ_RE", {}),
	(_k("capital", "share", "stock", "راس المال", "اسهم"), "EQ_CAP", {}),
]
RULES = {
	"Expense": EXPENSE_RULES,
	"Income": INCOME_RULES,
	"Asset": ASSET_RULES,
	"Liability": LIABILITY_RULES,
	"Equity": EQUITY_RULES,
}

TYPE_LINES = {
	"Bank": "BS_CASH",
	"Cash": "BS_CASH",
	"Receivable": "BS_TR",
	"Stock": "BS_INV",
	"Fixed Asset": "BS_PPE",
	"Accumulated Depreciation": "BS_PPE",
	"Capital Work in Progress": "BS_PPE",
	"Current Asset": "BS_OTH_C",
	"Temporary": "BS_OTH_C",
	"Payable": "BS_TP",
	"Stock Received But Not Billed": "BS_TP",
	"Asset Received But Not Billed": "BS_TP",
	"Service Received But Not Billed": "BS_TP",
	"Current Liability": "BS_OTH_LC",
	"Liability": "BS_OTH_LC",
	"Cost of Goods Sold": "OP_COS",
	"Stock Adjustment": "OP_COS",
	"Expenses Included In Valuation": "OP_COS",
	"Expenses Included In Asset Valuation": "OP_COS",
	"Depreciation": "OP_DEP",
	"Direct Income": "OP_REV",
	"Income Account": "OP_REV",
	"Indirect Income": "OP_OTH_INC",
}
ROOT_FALLBACK = {
	"Asset": "BS_OTH_C",
	"Liability": "BS_OTH_LC",
	"Equity": "EQ_RES",
	"Income": "OP_OTH_INC",
	"Expense": "OP_OTH_EXP",
}
DIRECT_WORDS = _k("direct", "cost of", "stock expense", "manufactur", "مباشر", "مصاريف المخزون", "تكلفة")
INDIRECT_WORDS = _k("indirect", "غير مباشر", "administrative", "اداري")


# A group with one of these names often holds unrelated accounts, so its children need a closer look
BROAD_PARENT_LINES = ("BS_FA_NC", "BS_BORR_C", "BS_BORR_NC")


def has_type_conflict(account):
	expected = EXPECTED_ROOT.get(account.get("account_type"))
	return bool(expected and account.get("root_type") and expected != account["root_type"])


def _matches(text, keyword):
	# Latin keywords start on a word boundary, so "development" does not match inside another word
	if keyword.isascii():
		return re.search(r"(?<![a-z])" + re.escape(keyword), text) is not None
	return keyword in text


def _function_of(account, parents):
	text = normalise(account.get("account_name")) + " | " + " | ".join(normalise(p) for p in parents)
	if any(_matches(text, w) for w in INDIRECT_WORDS):
		return ADMIN
	if account.get("account_type") in ("Direct Expense", "Cost of Goods Sold") or any(
		_matches(text, w) for w in DIRECT_WORDS
	):
		return COS
	return ADMIN


def suggest(account, parents=()):
	"""Return a draft mapping with a confidence percentage and the reason for it."""
	root = account.get("root_type")
	conflict = has_type_conflict(account)
	result, confidence, reason = {}, 0, ""

	sources = [(account.get("account_name"), 85, "account name")]
	if account.get("account_category"):
		sources.append((account["account_category"], 75, "account category"))
	account_type = None if conflict else account.get("account_type")

	def search(text):
		text = normalise(text)
		for keywords, line, extra in RULES.get(root, ()):
			for keyword in keywords:
				if _matches(text, keyword):
					return {"line_item": line, **extra}, keyword
		return None, None

	for text, score, label in sources:
		found, keyword = search(text)
		if found:
			result, confidence, reason = found, score, f"{label} contains '{keyword}'"
			break

	# a specific balance sheet type is stronger evidence than a word in the name
	strong = account_type in (
		"Bank",
		"Cash",
		"Receivable",
		"Stock",
		"Fixed Asset",
		"Accumulated Depreciation",
		"Payable",
	)
	special = result.get("line_item") in ("BS_ROU", "BS_IP", "BS_GW", "BS_INTANG", "BS_BIO", "BS_HFS")
	if account_type in TYPE_LINES and ((strong and not special) or not result):
		line = TYPE_LINES[account_type]
		if line.startswith("BS_") == (root in ("Asset", "Liability", "Equity")):
			agrees = result.get("line_item") == line
			result, confidence = {"line_item": line}, 95 if agrees or strong else 70
			reason = f"account type is '{account_type}'"

	if not result:
		for parent in parents:
			found, keyword = search(parent)
			if found:
				result, reason = found, f"parent account contains '{keyword}'"
				confidence = 40 if found["line_item"] in BROAD_PARENT_LINES else 55
				break
	if not result:
		result, confidence, reason = (
			{"line_item": ROOT_FALLBACK.get(root, "BS_OTH_C")},
			25,
			"no specific match",
		)

	if (
		root == "Expense"
		and result["line_item"].startswith("OP_")
		and result["line_item"]
		not in (
			"OP_FX",
			"OP_DISP",
			"OP_ECL",
		)
	):
		function = result.get("function") or _function_of(account, parents)
		result.setdefault(
			"nature",
			{"OP_COS": "Raw Materials and Consumables", "OP_DEP": DEP}.get(result["line_item"], OTHER),
		)
		result["function"] = function
	if conflict:
		confidence = min(confidence, 60)
		reason += f"; ignored account type '{account['account_type']}', which does not fit a {root} account"
	return {**result, "confidence": confidence, "reason": reason}
