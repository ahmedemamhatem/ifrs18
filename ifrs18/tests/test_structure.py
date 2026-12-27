# Copyright (c) 2026, ifrs18 contributors
# License: GNU General Public License v3. See license.txt

"""Static checks of the app's files. They need no site: python -m unittest ifrs18.tests.test_structure"""

import ast
import csv
import json
import re
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
MODULE = APP / "ifrs_18"
CORE_DOCTYPES = {"Company", "Account", "Cost Center", "Currency", "User", "Finance Book"}
FIELDTYPES = {
	"Check", "Column Break", "Currency", "Data", "Date", "Datetime", "HTML", "Int", "Link", "Long Text",
	"Percent", "Section Break", "Select", "Small Text",
	"Text Editor", "Table",
}  # fmt: skip
ROLES = {"System Manager", "IFRS 18 Manager", "IFRS 18 Reviewer", "Accounts Manager", "Auditor"}


def scrub(text):
	return text.lower().replace(" ", "_").replace("-", "_")


def load(folder):
	return {p: json.loads(p.read_text(encoding="utf-8")) for p in sorted((MODULE / folder).glob("*/*.json"))}


DOCTYPES = {d["name"]: d for d in load("doctype").values()}
REPORTS = {d["name"]: d for d in load("report").values()}
LINES = json.loads((APP / "setup_data" / "line_items.json").read_text(encoding="utf-8"))


class TestDocTypes(unittest.TestCase):
	def test_files_match_names(self):
		for path, doc in load("doctype").items():
			self.assertEqual(path.stem, scrub(doc["name"]))
			self.assertEqual(path.parent.name, scrub(doc["name"]))
			self.assertEqual(doc["module"], "IFRS 18")
			tree = ast.parse(path.with_suffix(".py").read_text(encoding="utf-8"))
			classes = {n.name for n in tree.body if isinstance(n, ast.ClassDef)}
			self.assertIn(doc["name"].replace(" ", ""), classes)

	def test_fields(self):
		for name, doc in DOCTYPES.items():
			fields = {f["fieldname"]: f for f in doc["fields"]}
			self.assertEqual(doc["field_order"], [f["fieldname"] for f in doc["fields"]], name)
			for field in doc["fields"]:
				where = f"{name}.{field['fieldname']}"
				self.assertIn(field["fieldtype"], FIELDTYPES, where)
				if field["fieldtype"] == "Link":
					self.assertIn(field["options"], CORE_DOCTYPES | set(DOCTYPES), where)
				if field["fieldtype"] == "Table":
					self.assertTrue(DOCTYPES[field["options"]].get("istable"), where)
				if field["fieldtype"] == "Select" and field.get("default"):
					self.assertIn(field["default"], field["options"].split("\n"), where)
				if field.get("fetch_from"):
					self.assertIn(field["fetch_from"].split(".")[0], fields, where)
				for expression in (field.get("depends_on"), field.get("mandatory_depends_on")):
					for used in re.findall(r"doc\.(\w+)", expression or ""):
						self.assertIn(used, fields, where)
			if doc.get("title_field"):
				self.assertIn(doc["title_field"], fields, name)
			for used in (doc.get("search_fields") or "").split(","):
				self.assertTrue(not used or used in fields, name)

	def test_permissions(self):
		for name, doc in DOCTYPES.items():
			if doc.get("istable"):
				continue
			self.assertEqual({p["role"] for p in doc["permissions"]}, ROLES, name)
			for permission in doc["permissions"]:
				if permission["role"] in ("Accounts Manager", "Auditor"):
					self.assertFalse({"write", "create", "delete", "submit"} & set(permission), name)
				if permission.get("submit"):
					self.assertTrue(doc.get("is_submittable"), name)

	def test_line_items_fit_the_doctype(self):
		fields = {f["fieldname"]: f for f in DOCTYPES["IFRS 18 Line Item"]["fields"]}
		codes = [line["code"] for line in LINES]
		self.assertEqual(len(codes), len(set(codes)))
		for line in LINES:
			self.assertTrue(line["label"] and line["label_ar"], line["code"])
			for key, value in line.items():
				self.assertIn(key, fields, line["code"])
				if fields[key]["fieldtype"] == "Select":
					self.assertIn(value, fields[key]["options"].split("\n"), (line["code"], key))
				if fields[key]["fieldtype"] == "Link":
					self.assertIn(value, codes, (line["code"], key))

	def test_natures_and_functions_agree(self):
		def options(doctype, fieldname):
			field = next(f for f in DOCTYPES[doctype]["fields"] if f["fieldname"] == fieldname)
			return set(field["options"].split("\n")) - {""}

		for fieldname, doctypes in {
			"nature": ("IFRS 18 Line Item", "IFRS 18 Account Mapping", "IFRS 18 Reclassification Item"),
			"function": ("IFRS 18 Line Item", "IFRS 18 Account Mapping", "IFRS 18 Function Allocation"),
		}.items():
			self.assertEqual(len({frozenset(options(d, fieldname)) for d in doctypes}), 1, fieldname)
			# every choice needs a line, or the presentation by nature or function would lose it
			self.assertEqual(
				options("IFRS 18 Account Mapping", fieldname),
				{x[fieldname] for x in LINES if x.get(fieldname)},
			)

	def test_profile_defaults_match_engine(self):
		from ifrs18.engine.core import DEFAULT_PROFILE

		fields = {f["fieldname"]: f for f in DOCTYPES["IFRS 18 Company Profile"]["fields"]}
		for key, value in DEFAULT_PROFILE.items():
			self.assertEqual(str(fields[key]["default"]), str(value), key)


class TestDesk(unittest.TestCase):
	def test_reports(self):
		builders = set(
			re.findall(r'^\t"(IFRS 18 [^"]+)": \w+,$', (APP / "engine/reports.py").read_text(), re.M)
		)
		self.assertEqual(set(REPORTS), builders)
		for name, doc in REPORTS.items():
			folder = MODULE / "report" / scrub(name)
			self.assertEqual(doc["report_name"], name)
			self.assertIn(f'"{name}"', (folder / f"{scrub(name)}.py").read_text())
			self.assertIn(f'frappe.query_reports["{name}"]', (folder / f"{scrub(name)}.js").read_text())

	def test_snapshot_reports_exist(self):
		field = next(
			f for f in DOCTYPES["IFRS 18 Statement Snapshot"]["fields"] if f["fieldname"] == "report"
		)
		self.assertLessEqual(set(field["options"].split("\n")), set(REPORTS))

	def test_navigation(self):
		known = {"DocType": set(DOCTYPES), "Report": set(REPORTS), "Workspace": {"IFRS 18"}}
		workspace = next(iter(load("workspace").values()))
		sidebar = next(iter(load("sidebar").values()))
		linked = set()
		for item in workspace["links"] + sidebar["items"]:
			if item["type"] == "Link":
				self.assertIn(item["link_to"], known[item["link_type"]])
				linked.add(item["link_to"])
		self.assertLessEqual(set(REPORTS), linked)
		cards = {d["name"]: d for d in load("number_card").values()}
		api = (APP / "api.py").read_text()
		for card in workspace["number_cards"]:
			method = cards[card["number_card_name"]]["method"]
			self.assertIn(f"def {method.rsplit('.', 1)[1]}(", api)
		blocks = json.loads(workspace["content"])
		shortcuts = {s["label"] for s in workspace["shortcuts"]}
		breaks = {x["label"] for x in workspace["links"] if x["type"] == "Card Break"}
		for block in blocks:
			if block["type"] == "shortcut":
				self.assertIn(block["data"]["shortcut_name"], shortcuts)
			if block["type"] == "card":
				self.assertIn(block["data"]["card_name"], breaks)

	def test_images_exist(self):
		for name in ("ifrs18-logo.svg", "ifrs18-logo.png"):
			self.assertTrue((APP / "public" / "images" / name).exists(), name)


class TestDocuments(unittest.TestCase):
	ROOT = APP.parent

	@unittest.skipUnless((ROOT / "docs").exists(), "documents are not part of an installed package")
	def test_links_and_names(self):
		documents = [self.ROOT / "README.md", *(self.ROOT / "docs").glob("*.md")]
		for path in documents:
			text = path.read_text(encoding="utf-8")
			for link in re.findall(r"\]\(([^)#]+)\)", text):
				if not link.startswith("http"):
					self.assertTrue((path.parent / link).exists(), f"{path.name}: {link}")
			for name in re.findall(r"\*\*(IFRS 18 [A-Z][\w ]+?)\*\*", text):
				roles_and_types = {*DOCTYPES, *REPORTS, *ROLES}
				self.assertIn(name, roles_and_types, path.name)


class TestReviewTexts(unittest.TestCase):
	def test_checks_point_to_real_targets(self):
		from ifrs18.engine import checks

		for code, (_paragraph, _title, (target, name)) in checks.CHECKS.items():
			known = {"Report": set(REPORTS), "List": set(DOCTYPES), "Profile": {None}}[target]
			self.assertIn(name, known, code)

	def test_note_types_and_answers_match_the_doctypes(self):
		from ifrs18.engine import advisor, intercompany, notes

		def options(doctype, fieldname):
			field = next(f for f in DOCTYPES[doctype]["fields"] if f["fieldname"] == fieldname)
			return [o for o in (field.get("options") or "").split("\n") if o]

		self.assertEqual(options("IFRS 18 Note", "note_type"), list(notes.NOTE_TYPES))
		self.assertEqual(
			options("IFRS 18 Elimination", "source"), [intercompany.RESULT, intercompany.BALANCE]
		)
		for answer in ({"provides_financing": "Yes"}, {"provides_financing": "No"}):
			for index in range(3):
				answers = {
					q["code"]: q["options"][min(index, len(q["options"]) - 1)] for q in advisor.QUESTIONS
				}
				for row in advisor.recommend({**answers, **answer}):
					if row["field"] and isinstance(row["value"], str):
						self.assertIn(row["value"], options("IFRS 18 Company Profile", row["field"]))


class TestTranslations(unittest.TestCase):
	PLACEHOLDER = re.compile(r"\{\d+\}")

	def test_arabic(self):
		with open(APP / "translations" / "ar.csv", encoding="utf-8", newline="") as f:
			rows = [row for row in csv.reader(f) if row]
		translated = {}
		for row in rows:
			self.assertGreaterEqual(len(row), 2, row)
			self.assertEqual(
				sorted(self.PLACEHOLDER.findall(row[0])), sorted(self.PLACEHOLDER.findall(row[1])), row[0]
			)
			translated[row[0]] = row[1]
		missing = sorted(self.collect() - set(translated))
		self.assertEqual(missing, [], f"{len(missing)} strings have no Arabic translation")

	def collect(self):
		"""Every message in code, and every label a user sees."""
		found = set()
		for path in APP.rglob("*.py"):
			if "tests" in path.parts:
				continue
			for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
				if (
					isinstance(node, ast.Call)
					and isinstance(node.func, ast.Name)
					and node.func.id == "_"
					and isinstance(node.args[0], ast.Constant)
				):
					found.add(node.args[0].value)
		for path in [*APP.rglob("*.js"), *APP.rglob("*.html")]:
			found |= set(re.findall(r'__\(\s*"([^"]+)"', path.read_text(encoding="utf-8")))
		for doc in DOCTYPES.values():
			found |= {f["label"] for f in doc["fields"] if f.get("label")}
			found |= {x["description"] for x in [doc, *doc["fields"]] if x.get("description")}
			found |= {f["options"] for f in doc["fields"] if f["fieldtype"] == "HTML" and f.get("options")}
			for field in doc["fields"]:
				if field["fieldtype"] == "Select":
					found |= {o for o in field["options"].split("\n") if o and o != o.upper()}
		# labels that the engine returns in English and the report layer translates
		for name in ("core", "position", "cashflow", "reports"):
			source = (APP / "engine" / f"{name}.py").read_text(encoding="utf-8")
			found |= {
				label
				for label in re.findall(
					r'"((?:Total|Net|Cash|Changes?|Adjust|Opening|Closing|Attrib|Owners|Non-|Other comp|Transac|Profit|Gross|Operating profit|Income and)[a-z ,-][^"_\n]*)"',
					source,
				)
				if label not in ("Cash Flows",)
			}
		workspace = next(iter(load("workspace").values()))
		found |= {x["label"] for x in workspace["links"] + workspace["shortcuts"] + workspace["number_cards"]}
		found |= {
			re.sub(r"<[^>]+>", "", block["data"]["text"])
			for block in json.loads(workspace["content"])
			if block["type"] == "header"
		}
		found |= {card["label"] for card in load("number_card").values()}
		found |= {"High", "Medium", "Low", "Whole Period", "Yearly", "Half-Yearly", "Quarterly", "Monthly"}
		from ifrs18.engine import advisor, alerts, checks, intercompany

		found |= advisor.all_texts() | checks.all_texts()
		found |= {alerts.NEW, alerts.STOPPED, alerts.SIGN, alerts.LARGE, alerts.USE, "Invoices", "Journals"}
		found |= {intercompany.MATCHED, intercompany.DIFFERENT, intercompany.ONE_SIDED}
		return found | set(REPORTS) | set(DOCTYPES)


if __name__ == "__main__":
	unittest.main()
