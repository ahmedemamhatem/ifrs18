# Copyright (c) 2026, ifrs18 contributors
# License: GNU General Public License v3. See license.txt

"""Drafts the notes on presentation in English and Arabic. Pure Python, no Frappe.

Parts that only the company can write are marked ``[[ like this ]]``. A note cannot be approved while a
mark is left. The text is our own wording and does not reproduce the standard.
"""

import html

BASIS = "Basis of Presentation"
ACTIVITIES = "Main Business Activities"
NATURE = "Operating Expenses by Nature"
MEASURES = "Performance Measures"
TRANSITION = "Transition to IFRS 18"
NOTE_TYPES = (BASIS, ACTIVITIES, NATURE, MEASURES, TRANSITION)
OPEN, CLOSE = "[[", "]]"

TEXT = {
	"en": {
		"basis": "The financial statements of {company} are presented under IFRS 18 Presentation and Disclosure in Financial Statements for the period {period}. Amounts are in {currency}.",
		"categories": "Income and expenses are classified as operating, investing, financing, income taxes or discontinued operations. Operating profit includes all income and expenses that do not belong to another category, including unusual items.",
		"by_function": "Operating expenses are presented by function, because this shows how the company manages its costs. Note {q}Operating Expenses by Nature{q} gives the related amounts by nature.",
		"by_nature": "Operating expenses are presented by nature, because this shows the main components of the company's costs.",
		"mixed": "Some operating expenses are presented by nature and others by function, because this gives the most useful summary of the company's costs.",
		"cost_of_sales": "Cost of sales includes [[describe the costs included, for example materials, labour and production overheads]].",
		"fx_trace": "Exchange differences are classified in the same category as the item that caused them.",
		"fx_operating": "Exchange differences are classified in operating, because identifying the item that caused them needs undue cost or effort.",
		"zakat_tax": "Zakat is presented together with income taxes.",
		"zakat_operating": "Zakat is presented within operating profit.",
		"prohibited": "Income and expenses from all borrowings are classified in operating. A subtotal before financing and income taxes is therefore not presented.",
		"cash_flows": "The statement of cash flows uses the indirect method and starts from operating profit.",
		"activity_intro": "The company assessed its main business activities for the reporting entity as a whole.",
		"invests_in_financial_assets": "The company invests in financial assets as a main business activity. The related income and expenses are classified in operating.",
		"invests_in_property": "The company invests in property as a main business activity. The related income and expenses are classified in operating.",
		"provides_financing": "The company provides financing to customers as a main business activity. The related income and expenses are classified in operating.",
		"evidence": "Basis for the assessment: {text}",
		"changed": "[[State whether the outcome of the assessment changed during the period. If it changed, give the date and the effect.]]",
		"nature_intro": "The table shows the amounts of depreciation, amortisation, employee benefits, impairment and inventory write-downs, and the line items that include them.",
		"nature_cost": "The amounts are the expenses recognised in the period. [[If costs were capitalised into inventory or other assets, say so and name the assets.]]",
		"measures_intro": "Management-defined performance measures show management's view of one aspect of the financial performance of the company as a whole. They are not necessarily comparable with measures of other companies that have similar labels or descriptions.",
		"communicates": "What it shows: {text}",
		"useful": "Why it is useful: {text}",
		"calculated": "How it is calculated: {text}",
		"tax_method": "How tax effects are determined: {text}",
		"measure_changes": "Changes from the previous period: {text}",
		"transition_intro": "The company applies IFRS 18 for the first time in the period {period}. The change is applied retrospectively. It changes the presentation of income and expenses and does not change profit or equity.",
		"transition_early": "The company applies IFRS 18 before its mandatory date.",
		"transition_table": "The table reconciles the amounts previously presented under IAS 1 for the period {prior} to the restated amounts.",
		"line": "Line item",
		"nature": "Nature",
		"included": "Included in",
		"total": "Total",
		"adjustment": "Reconciling item",
		"tax": "Tax effect",
		"nci": "Effect on non-controlling interests",
		"ias1": "Previously presented (IAS 1)",
		"ifrs18": "Presented under IFRS 18",
		"amount": "Amount",
		"profit": "Profit or loss",
	},
	"ar": {
		"basis": "تعرض القوائم المالية لشركة {company} وفق المعيار الدولي للتقرير المالي 18 «العرض والإفصاح في القوائم المالية» عن الفترة {period}. المبالغ بعملة {currency}.",
		"categories": "تصنف الإيرادات والمصروفات إلى تشغيلية واستثمارية وتمويلية وضرائب دخل وعمليات متوقفة. يشمل الربح التشغيلي كل ما لا ينتمي إلى فئة أخرى، بما في ذلك البنود غير المعتادة.",
		"by_function": "تعرض المصروفات التشغيلية حسب الوظيفة لأن ذلك يوضح كيفية إدارة الشركة لتكاليفها. يوضح إيضاح «المصروفات التشغيلية حسب الطبيعة» المبالغ المرتبطة بها.",
		"by_nature": "تعرض المصروفات التشغيلية حسب الطبيعة لأن ذلك يوضح المكونات الرئيسية لتكاليف الشركة.",
		"mixed": "تعرض بعض المصروفات التشغيلية حسب الطبيعة وبعضها حسب الوظيفة، لأن ذلك يقدم الملخص الأكثر فائدة لتكاليف الشركة.",
		"cost_of_sales": "تشمل تكلفة المبيعات [[صف التكاليف المدرجة، مثل المواد والعمالة والتكاليف الصناعية غير المباشرة]].",
		"fx_trace": "تصنف فروق العملة في فئة البند الذي نتجت عنه.",
		"fx_operating": "تصنف فروق العملة ضمن التشغيل، لأن تحديد البند الذي نتجت عنه يتطلب تكلفة أو جهدًا لا مبرر له.",
		"zakat_tax": "تعرض الزكاة مع ضرائب الدخل.",
		"zakat_operating": "تعرض الزكاة ضمن الربح التشغيلي.",
		"prohibited": "تصنف إيرادات ومصروفات جميع القروض ضمن التشغيل. لذلك لا يعرض مجموع فرعي قبل التمويل وضرائب الدخل.",
		"cash_flows": "تعد قائمة التدفقات النقدية بالطريقة غير المباشرة وتبدأ من الربح التشغيلي.",
		"activity_intro": "قيمت الشركة أنشطة أعمالها الرئيسية على مستوى المنشأة المعدة للتقرير ككل.",
		"invests_in_financial_assets": "تستثمر الشركة في أصول مالية كنشاط أعمال رئيسي. تصنف الإيرادات والمصروفات المرتبطة به ضمن التشغيل.",
		"invests_in_property": "تستثمر الشركة في العقارات كنشاط أعمال رئيسي. تصنف الإيرادات والمصروفات المرتبطة به ضمن التشغيل.",
		"provides_financing": "تقدم الشركة التمويل للعملاء كنشاط أعمال رئيسي. تصنف الإيرادات والمصروفات المرتبطة به ضمن التشغيل.",
		"evidence": "أساس التقييم: {text}",
		"changed": "[[اذكر ما إذا تغيرت نتيجة التقييم خلال الفترة. إذا تغيرت فاذكر التاريخ والأثر.]]",
		"nature_intro": "يوضح الجدول مبالغ الإهلاك والإطفاء ومنافع الموظفين والانخفاض في القيمة وتخفيض المخزون، والبنود التي تشملها.",
		"nature_cost": "المبالغ هي المصروفات المعترف بها خلال الفترة. [[إذا رسملت تكاليف ضمن المخزون أو أصول أخرى فاذكر ذلك وسم الأصول.]]",
		"measures_intro": "تعبر مقاييس الأداء المحددة من الإدارة عن وجهة نظر الإدارة في جانب من الأداء المالي للشركة ككل، وهي ليست بالضرورة قابلة للمقارنة مع مقاييس شركات أخرى تحمل أسماء أو أوصافًا مماثلة.",
		"communicates": "ما يعبر عنه: {text}",
		"useful": "سبب فائدته: {text}",
		"calculated": "طريقة حسابه: {text}",
		"tax_method": "طريقة تحديد الأثر الضريبي: {text}",
		"measure_changes": "التغييرات عن الفترة السابقة: {text}",
		"transition_intro": "تطبق الشركة المعيار الدولي للتقرير المالي 18 لأول مرة في الفترة {period}، بأثر رجعي. يغير المعيار عرض الإيرادات والمصروفات ولا يغير الربح أو حقوق الملكية.",
		"transition_early": "تطبق الشركة المعيار قبل تاريخه الإلزامي.",
		"transition_table": "يسوي الجدول المبالغ المعروضة سابقًا وفق معيار المحاسبة الدولي 1 عن الفترة {prior} مع المبالغ المعاد عرضها.",
		"line": "البند",
		"nature": "الطبيعة",
		"included": "مدرج ضمن",
		"total": "الإجمالي",
		"adjustment": "بند التسوية",
		"tax": "الأثر الضريبي",
		"nci": "الأثر على الحقوق غير المسيطرة",
		"ias1": "العرض السابق (معيار المحاسبة الدولي 1)",
		"ifrs18": "العرض وفق المعيار 18",
		"amount": "المبلغ",
		"profit": "الربح أو الخسارة",
	},
}


def required_notes(profile, has_measures, is_first_year):
	"""The notes this company needs for this period."""
	needed = [BASIS]
	if any(profile[k] for k in ("invests_in_financial_assets", "invests_in_property", "provides_financing")):
		needed.append(ACTIVITIES)
	if profile["expense_presentation"] != "By Nature":
		needed.append(NATURE)
	if has_measures:
		needed.append(MEASURES)
	if is_first_year:
		needed.append(TRANSITION)
	return needed


def has_open_parts(*texts):
	return any(OPEN in (text or "") for text in texts)


def money(value):
	value = round(float(value or 0), 2)
	if not value:
		return "-"
	return f"{value:,.2f}" if value > 0 else f"({-value:,.2f})"


def write(note_type, lang, data, translate):
	"""Return the note as HTML. ``translate(text, lang)`` supplies the names of lines and natures."""
	text = TEXT[lang]
	esc = lambda value: html.escape(str(value or ""))
	label = lambda value: esc(translate(value, lang))
	parts = []
	# the desk editor keeps these attributes and plain table rows, and drops other wrappers and headers
	rtl = ' class="ql-direction-rtl ql-align-right" style="direction: rtl"' if lang == "ar" else ""

	def say(key, **values):
		values = {k: esc(v) for k, v in values.items()}
		parts.append(f"<p{rtl}>{text[key].format(q='&quot;', **values)}</p>")

	def table(headings, rows, numeric_from=1):
		align = lambda index: ' style="text-align: end"' if index >= numeric_from else ""
		cells = lambda row: "".join(f"<td{align(i)}>{cell}</td>" for i, cell in enumerate(row))
		lines = [[f"<b>{h}</b>" for h in headings], *rows]
		body = "".join(f"<tr>{cells(line)}</tr>" for line in lines)
		direction = ' style="direction: rtl"' if lang == "ar" else ""
		parts.append(f'<table class="table table-bordered"{direction}><tbody>{body}</tbody></table>')

	profile = data["profile"]
	if note_type == BASIS:
		say("basis", company=data["company"], period=data["period"], currency=data["currency"])
		say("categories")
		say(
			{"By Function": "by_function", "By Nature": "by_nature"}.get(
				profile["expense_presentation"], "mixed"
			)
		)
		if profile["expense_presentation"] != "By Nature":
			say("cost_of_sales")
		say("fx_trace" if profile["fx_policy"] == "Trace to Source" else "fx_operating")
		if data.get("has_zakat"):
			say("zakat_operating" if profile["zakat_treatment"] == "Operating" else "zakat_tax")
		if data.get("subtotal_prohibited"):
			say("prohibited")
		say("cash_flows")

	elif note_type == ACTIVITIES:
		say("activity_intro")
		for field in ("invests_in_financial_assets", "invests_in_property", "provides_financing"):
			if profile[field]:
				say(field)
		if data.get("evidence"):
			say("evidence", text=data["evidence"])
		say("changed")

	elif note_type == NATURE:
		say("nature_intro")
		rows = []
		for row in data["natures"]:
			included = ", ".join(esc(name[lang]) for name in row["lines"]) or "-"
			rows.append(
				[label(row["nature"]), *(money(row["values"].get(k)) for k, _l in data["columns"]), included]
			)
		headings = [text["nature"], *(esc(period) for _k, period in data["columns"]), text["included"]]
		table(headings, rows)
		say("nature_cost")

	elif note_type == MEASURES:
		say("measures_intro")
		for measure in data["measures"]:
			parts.append(f"<h4{rtl}>{esc(measure['name'])}</h4>")
			for key, value in measure["texts"]:
				if value:
					say(key, text=value)
			rows = [[label(measure["start_label"]), money(measure["start"]), "", ""]]
			rows += [
				[esc(i["label"]), money(i["adjustment"]), money(i["tax"]), money(i["nci"])]
				for i in measure["items"]
			]
			rows.append([f"<b>{esc(measure['name'])}</b>", f"<b>{money(measure['total'])}</b>", "", ""])
			table([text["adjustment"], text["amount"], text["tax"], text["nci"]], rows)

	elif note_type == TRANSITION:
		say("transition_intro", period=data["period"])
		if data.get("early"):
			say("transition_early")
		say("transition_table", prior=data["prior"])
		rows = [[label(t["caption"]), esc(t["line"][lang]), money(t["amount"])] for t in data["transition"]]
		rows.append(
			[
				f"<b>{text['profit']}</b>",
				"",
				f"<b>{money(sum(t['amount'] for t in data['transition']))}</b>",
			]
		)
		table([text["ias1"], text["ifrs18"], text["amount"]], rows, numeric_from=2)

	return "".join(parts)
