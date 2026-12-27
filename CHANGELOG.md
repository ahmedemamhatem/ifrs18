# Changelog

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
