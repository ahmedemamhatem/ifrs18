# Technical reference

For developers who maintain or extend the app.

## Layers

```
report/*.py, api.py            thin entry points
        |
engine/reports.py              columns, rows, messages (Frappe)
        |
engine/gl.py                   read-only queries, permissions, FX voucher lookup (Frappe)
        |
engine/core.py  position.py    pure Python: no Frappe import, tested without a site
       cashflow.py  consolidate.py  suggest.py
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
| IFRS 18 Company Profile | One per company |
| IFRS 18 Account Mapping | One per account. Suggested or Approved |
| IFRS 18 Function Rule | Child table: Function Allocation |
| IFRS 18 Reclassification | Submittable |
| IFRS 18 Performance Measure | Child table with accounts, lines or fixed amounts |
| IFRS 18 Elimination | Submittable, group company only |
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

## Ledger queries

- Excludes cancelled entries. Movements also exclude Period Closing Vouchers and opening entries.
- Uses grouped sums, one query for each period.
- Applies `build_match_conditions("GL Entry")`, so user permissions work as in ERPNext.
- Never writes to an ERPNext table.

## Whitelisted methods

| Method | Checks |
|---|---|
| `ifrs18.api.suggest_mappings` | POST, company read, create permission on mappings |
| `ifrs18.api.approve_mappings` | POST, write permission on each mapping, reviewer role |
| `ifrs18.api.export_pack` | Company, access to each report, export permission on GL Entry |
| `ifrs18.api.card_*` | Access to the related report |
| `IFRS 18 Statement Snapshot.check_ledger` | Read permission on the snapshot |

## Hooks

| Hook | Purpose |
|---|---|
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
vouchers with exchange differences is the main cost on large sites. Speed has not been measured on a large ledger. Try your
own data on a copy of the site first.
