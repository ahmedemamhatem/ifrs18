# Testing

## Without a site

```bash
python -m unittest ifrs18.tests.test_engine ifrs18.tests.test_structure ifrs18.tests.test_review -v
```

| File | Covers |
|---|---|
| `test_engine.py` | Classification, subtotals, main activities, function splits, exchange differences, cash flow, equity, eliminations, transition, performance measures, periods and suggestions |
| `test_review.py` | Learning and use of accounts, intercompany matching, unusual movements, guided setup, compliance checks and notes in both languages |
| `test_structure.py` | DocType, report, workspace and navigation files: fields, links, permissions, names, seeded lines and translations |

The engine tests include randomly generated ledgers that check these rules:

- Categories add up to ledger profit
- Assets equal liabilities plus equity
- The cash flow statement equals the movement in cash
- The transition reconciliation has the same profit on both sides
- A drafted elimination always balances

## With a site

```bash
bench --site <test site> set-config allow_tests 1 --parse
bench --site <test site> run-tests --app ifrs18
```

Use an empty test site. **Never run tests on a production site.** The integration tests post vouchers, compare profit with
ERPNext's own report, and check permissions, approval by a second person, snapshots, export, consolidation, drafted eliminations, the guided setup, notes and the compliance check.

## Continuous integration

`ci.yml` runs on ERPNext 15 and 16. It installs the app, builds assets, runs all tests, migrates twice, then uninstalls
and checks that no DocType or role is left, and that a dry run deletes nothing. `linters.yml` runs Ruff, a JavaScript syntax check and Semgrep with Frappe's rules.

## Before a release

1. Both workflows pass, and the PDF files are rebuilt with `docs/build_pdf.py` if a document changed.
2. On a copy of a real site, compare profit with ERPNext and total assets with its Balance Sheet.
3. Open each report on both versions, in English and Arabic. Print one statement and export the pack.
4. Run the guided setup, draft the notes and draft the eliminations of a group.
