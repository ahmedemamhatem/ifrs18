# Changelog

## 1.1.3

- Elimination form: the items table uses the full width
- Elimination form: a new entry no longer starts with a default company that is not a group
- Arabic: the posting date has the same name in messages, the guide and the form

Upgrade with `bench migrate`. Existing data does not change.

## 1.1.2

Fixes

- Eliminations and reclassifications with balance sheet lines were counted once in every period. They now have a
  **Period Start** and count only in a statement for exactly that period
- **Compare With Ledger** trusted the copy of the snapshot that the browser sent. It now uses the stored one, and so does
  **Rewrite From Figures** on notes
- Users who can see only part of a ledger, for example by cost center, could open snapshots, notes and eliminations of the
  whole company, and could mark a snapshot as changed by mistake. Both are blocked, and their reports say that the figures
  are incomplete
- The names of the approver and the preparer of a mapping can no longer be set by the browser
- Workspace cards show N/A instead of an error to users without access to the reports
- The Excel export no longer fails on names with control characters

New

- Company profile: **Another Person Must Approve**. Off by default
- Compliance Check: asks for judgement when policies, function rules, performance measures or added lines changed
  after the last review

Upgrade with `bench migrate`, then restart. Submitted entries with balance sheet lines and no period start still count as
before, and the reports ask you to amend them. For mappings made before this version, the preparer is the person who
created them.

## 1.1.1

- Compliance Check: "A reviewer approved every classification in use" now fails when accounts have no mapping at
  all. It wrongly passed before
- Arabic: field help texts, the workspace heading and its number cards are translated
- Wider result and severity columns, so that labels are not cut off

Upgrade with `bench migrate`. Existing data does not change.

## 1.1.0

- Compliance Check report: 21 requirements with a result, the paragraph number and a link to the fix
- Guided setup that recommends policies and keeps the answers as evidence
- Suggestions learn from approved mappings in all companies you can read, and look at the vouchers that post to
  each account
- Intercompany Matching report, and draft eliminations for amounts that both companies recorded
- Draft notes in English and Arabic: basis of presentation, main business activities, expenses by nature,
  performance measures and transition
- Unusual Movements report, including accounts whose use changed after approval
- The Excel pack now also contains the compliance check and the unusual movements

Upgrade with `bench migrate`. Existing mappings, policies and documents do not change.

## 1.0.0

First release, for ERPNext 15 and 16.

- Primary statements: profit or loss, comprehensive income, financial position, cash flows, changes in equity
- Notes: operating expenses by nature, performance measure reconciliation
- Transition reconciliation from IAS 1 to IFRS 18
- Consolidated profit or loss and financial position with eliminations
- Readiness and Exceptions report
- Account mappings with suggestions in English and Arabic, and reviewer approval
- Company profile for main business activities and policy choices
- Function rules, reclassifications and statement snapshots
- Manual in PDF (English) and user guide in PDF (Arabic)
- Excel export of the statement pack
