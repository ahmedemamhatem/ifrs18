# Technical reference

For developers who maintain or extend the app.

## Layers

```
report/*.py, api.py            thin entry points
        |
engine/reports.py  review.py   columns, rows, messages, figures for the notes (Frappe)
        |
engine/gl.py  group_gl.py      read-only queries, permissions, FX voucher lookup (Frappe)
        |
engine/core.py  position.py    pure Python: no Frappe import, tested without a site
       cashflow.py  consolidate.py  suggest.py  evidence.py
       intercompany.py  alerts.py  advisor.py  checks.py  notes.py
```

`compat.py` holds the differences between versions 15 and 16. Do not test the Frappe version anywhere else, except in `hooks.py`, which
loads before a site exists.

## Data conventions

- A **ledger row** has `account`, `cost_center`, `key` and `amount` (debit minus credit). `key` identifies a column: a period,
  or a company in a consolidated report.
- A **fact** is one classified slice of profit or loss. Income is positive and expense negative.
- The **catalog** maps a line code to its definition.

## DocTypes

| DocType | Notes |
|---|---|
| IFRS 18 Line Item | Seeded from `setup_data/line_items.json` on install and migrate |
| IFRS 18 Company Profile | One per company. Child table IFRS 18 Setup Answer keeps the guided setup |
| IFRS 18 Account Mapping | One per account. Suggested or Approved |
| IFRS 18 Function Rule | Child table: Function Allocation |
| IFRS 18 Reclassification | Submittable |
| IFRS 18 Performance Measure | Child table with accounts, lines or fixed amounts |
| IFRS 18 Elimination | Submittable, group company only. `source` is set on drafts from the matching report |
| IFRS 18 Note | Submittable. English and Arabic text. Submission is blocked while `[[` is left |
| IFRS 18 Statement Snapshot | Submittable. Stores rows and a SHA-256 fingerprint of codes and rounded amounts |

## Classification order

1. `resolve_mappings`: the account's own mapping, or the nearest mapped parent.
2. `trace_exchange_differences`: only for accounts mapped to `OP_FX`.
3. `resolve_line`: moves a line to its `operating_line` when the profile requires it, using `activity_rule`.
4. `get_allocations`: splits by function. The last part takes the remainder, so no fraction is lost.
5. `presented_expense_line`: moves an operating expense to its nature or function line.
6. `reclassification_facts`: adds two equal and opposite facts.

Unmapped profit or loss goes to `OP_UNMAPPED`. Unmapped balances go to `BS_UNM_A`, `BS_UNM_L` or `BS_UNM_E`.

## Exchange differences

For each voucher with an exchange difference, all legs are read.

- **Revaluation journals:** each balance is restated on its own, so its movement is its exact share.
- **Other vouchers:** the difference belongs to the settled item, not to the cash used. One category among the settled items gives a
  clear answer. Otherwise the amount goes to operating and the voucher is listed in the readiness report.

## Cash flow

For a balanced ledger, the change in cash equals the opposite change in all other accounts. Each of those movements goes to one
line. A wrong mapping can put an amount on the wrong line, but the total still agrees with cash.

Non-operating results go directly to their cash flow line. Non-cash expenses are added back, and the opposite amount goes to
the line of the related balance.

## Suggestions

`suggest.suggest` drafts from names and types. `evidence.improve` then applies approved mappings (`build_memory`, `recall`) and
use (`find_usage`, rules in `USAGE_RULES`). Approved mappings come from `frappe.get_list`, so user permissions limit which
companies are learned from.

## Intercompany matching

`group_gl.get_sides` returns what each company recorded with another, as debit minus credit. The two sides of a pair have
opposite signs. `intercompany.match` compares them and `draft_rows` reverses the smaller amount on both sides, so a draft
always balances. Purchases that go to a balance sheet account are eliminated against cost of sales.

## Compliance check

`review.compliance_figures` collects plain figures and `checks.evaluate` turns them into results. To add a check, add it to `CHECKS`,
add its texts to `DETAILS` and add a figure. The tests require one result for each check, and an Arabic translation.

## Ledger queries

- Excludes cancelled entries. Movements also exclude Period Closing Vouchers and opening entries.
- Uses grouped sums, one query for each period.
- Applies `build_match_conditions("GL Entry")`, so user permissions work as in ERPNext.
- Never writes to an ERPNext table.

## Periods of entries

`core.entry_applies` decides whether a reclassification or elimination counts in a period. With `from_date`, the period must
match exactly. Without it, the period must contain `posting_date`. Documents with balance sheet lines need `from_date`.

## Approval and access

`approval.is_restricted` reads the user's match conditions on GL Entry. Any condition besides `company` means that the user sees
part of the ledger. `approval.check_second_person` applies the company profile's `separate_approver` setting.

## Whitelisted methods

| Method | Checks |
|---|---|
| `ifrs18.api.suggest_mappings` | POST, company read, create permission on mappings |
| `ifrs18.api.approve_mappings` | POST, write permission on each mapping, reviewer role |
| `ifrs18.api.get_setup_questions`, `preview_setup` | Company and profile read. Ledger hints also need report access to GL Entry |
| `ifrs18.api.apply_setup` | POST, write or create permission on the profile |
| `ifrs18.api.draft_eliminations` | POST, every company of the group, access to the report, create permission on eliminations |
| `ifrs18.api.draft_notes`, `IFRS 18 Note.rewrite` | Company, access to the Compliance Check, create or write permission on notes |
| `ifrs18.api.export_pack` | Company, access to each report, export permission on GL Entry |
| `ifrs18.api.card_*` | Access to the related report. Returns no value without it |
| `IFRS 18 Statement Snapshot.check_ledger` | Read permission on the stored snapshot, and access to the whole ledger |

Document methods load the document from the database, because a browser sends its own copy.

## Hooks

| Hook | Purpose |
|---|---|
| `has_permission`, `permission_query_conditions` | Hide snapshots, notes and eliminations from users who see part of the ledger |
| `before_install` | Creates the two roles |
| `after_install`, `after_migrate` | Creates missing lines and refreshes technical fields. Keeps user labels and order |
| `Company.on_trash` | Deletes the setup of a deleted company. Submitted documents still block deletion |
| `weekly_long` | Checks up to 20 snapshots |
| `after_uninstall` | Removes the roles and the desktop icon. Does nothing on a dry run |

## Extend

**Add a line:** create an IFRS 18 Line Item in the desk, or add it to `line_items.json` with English and Arabic labels.

**Add a report:** write a function that takes `filters` and returns `columns` and `data`, add it to `BUILDERS` in
`engine/reports.py`, and create the report files. `test_structure.py` checks the names.

**Add suggestion words:** edit the rule lists in `engine/suggest.py`. The first match wins, so put specific words first. Add a
test.

**Translate:** add a file to `translations/`. Line labels in Arabic are stored on the line item.

## Performance

A statement runs one grouped query for each period, plus a voucher lookup when exchange differences are traced. The number of
vouchers with exchange differences is the main cost on large sites. **Use Changed Since Approval** reads every entry of the approved
accounts, grouped by voucher type. Speed has not been measured on a large ledger. Try your
own data on a copy of the site first.
