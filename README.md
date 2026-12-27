<p align="center">
  <img src="ifrs18/public/images/ifrs18-logo.png" width="112" alt="Logo">
</p>

<h1 align="center">IFRS 18 for ERPNext</h1>

Financial statements, notes and the transition reconciliation required by IFRS 18
*Presentation and Disclosure in Financial Statements*, built directly from the ERPNext General Ledger.

IFRS 18 replaces IAS 1 for annual periods beginning on or after **1 January 2027**. It applies retrospectively,
so a company with a calendar year also needs its 2026 comparatives in the new format.

**The app only reads your ledger.** It never posts, changes or cancels a GL Entry. Classification lives in its
own documents, so ERPNext's own reports keep working exactly as before.

> [!IMPORTANT]
> The app does not certify compliance. A qualified person must approve the account mappings, the main business
> activity judgement and the final statements.

## Contents

- [What you get](#what-you-get)
- [How it works](#how-it-works)
- [Compatibility](#compatibility)
- [Installation](#installation)
- [First statement in seven steps](#first-statement-in-seven-steps)
- [Limits](#limits)
- [Documentation](#documentation)
- [Development](#development)

## What you get

| Report | What it shows |
|---|---|
| Statement of Profit or Loss | Operating, investing, financing, income taxes and discontinued operations, with the required subtotals |
| Statement of Comprehensive Income | Profit plus other comprehensive income, split by whether it can be reclassified |
| Statement of Financial Position | Current and non-current lines, with goodwill on its own line |
| Statement of Cash Flows | Indirect method starting from operating profit, as the amended IAS 7 requires |
| Statement of Changes in Equity | Opening balance, movements and closing balance for each equity component |
| Operating Expenses by Nature | Depreciation, amortisation, employee benefits, impairments and inventory write-downs, by line |
| Performance Measure Reconciliation | Each management-defined performance measure, with tax and non-controlling interest effects |
| Transition Reconciliation | IAS 1 to IFRS 18, line by line, in both directions |
| Consolidated Profit or Loss | Company columns, eliminations and group total |
| Consolidated Financial Position | Company columns, eliminations and group total |
| Readiness and Exceptions | Everything that still needs a decision before you issue statements |
| Compliance Check | 21 requirements with pass, fail or needs your judgement, the paragraph number and a link to the fix |
| Unusual Movements | Large, new, stopped or reversed amounts, and accounts whose use changed after approval |
| Intercompany Matching | What group companies recorded with each other, and where they disagree |

It also includes:

- **Guided setup** that asks plain questions, recommends a policy for each answer with the reason, and keeps the
  answers as evidence for auditors.
- **Mapping suggestions** from English and Arabic account names, earlier approvals in your companies and the vouchers
  that post to the account. Every suggestion shows its confidence and reason, and stays a draft until a reviewer
  approves it.
- **Draft eliminations** for sales, expenses and balances that both group companies recorded.
- **Draft notes** in English and Arabic, written from your figures and policies.
- **Main business activities** for companies that invest or lend, including the case where the subtotal "profit
  before financing and income taxes" is not allowed.
- **Exchange differences** traced through the voucher to the item that caused them.
- **Function rules** that split one account by cost center, such as salaries between cost of sales and administration.
- **Statement snapshots** that freeze an issued statement and warn you if the ledger changes afterwards.
- **Excel export** of the full single-company pack, plus printing, drill-down to the General Ledger and Arabic labels.

## How it works

```mermaid
flowchart LR
    GL[(GL Entry<br/>read only)] --> L[Ledger reader]
    M[Account mappings<br/>approved by a reviewer] --> E
    P[Company profile<br/>activities and policies] --> E
    R[Function rules and<br/>reclassifications] --> E
    L --> E[Pure Python engine]
    E --> S[Primary statements]
    E --> N[Notes and transition]
    E --> C[Consolidated statements]
    X[Eliminations] --> C
    S --> Z[Snapshots, print, Excel]
```

Three rules keep the figures reliable:

1. **Nothing is dropped.** An unmapped account appears on its own red line inside operating profit, or in its own
   section of the statement of financial position.
2. **Cash flow comes from the ledger.** Every non-cash movement goes to exactly one line, so the statement always
   equals the movement in cash.
3. **Warnings sit above the figures.** Unapproved mappings, unclear exchange differences, missing eliminations and
   statements that do not balance are reported at the top of the report.

## Compatibility

| | ERPNext 15 | ERPNext 16 |
|---|---|---|
| Frappe | 15.40.4 or later | 16 |
| Python in CI | 3.11 | 3.14 |
| Branch | `main` | `main` |

One branch supports both versions. The app adds no Python packages, no custom fields and no overrides of ERPNext.
The workflow in `.github/workflows/ci.yml` installs, tests, migrates and uninstalls the app on both versions.
Check that it passes for your commit before you install in production.

## Installation

**Frappe Cloud:** add the app to your bench group, deploy, then install it on the site.

**Self-hosted:**

```bash
bench get-app <repository URL>
bench --site <site> install-app ifrs18
```

Back up the site and try the app on a copy first. Uninstalling removes the app's own documents and roles. Your
ledger is not affected.

## First statement in seven steps

1. Give one person the role **IFRS 18 Manager** and another **IFRS 18 Reviewer**. Both also need an ERPNext
   accounting role that can read GL Entry reports.
2. Open **IFRS 18 Company Profile**, select **Guided Setup** and answer the questions.
3. Open **IFRS 18 Account Mapping** and select **Suggest Mappings**.
4. Correct the drafts, low confidence first, and approve them.
5. Open **IFRS 18 Readiness and Exceptions** and clear the high-severity rows.
6. Open **IFRS 18 Statement of Profit or Loss**.
7. Draft the notes, then open **IFRS 18 Compliance Check** to see what is left.

The [setup guide](docs/setup-guide.md) explains each decision.

## Limits

These are not included:

- Insurance contracts (IFRS 17) and the detailed rules for hedging instruments
- Translation of foreign subsidiaries. All companies in a consolidated report must share one currency
- A consolidated cash flow statement or consolidated statement of changes in equity
- Automatic eliminations of investments in subsidiaries, unrealised profit and non-controlling interests. You enter
  these yourself
- XBRL filing, additional earnings per share measures and segment reporting
- Costs capitalised into inventory or assets, in the note on expenses by nature. The report says so
- Notes other than the five presentation notes the app drafts. You complete and approve each draft

## Documentation

**PDF:** [Complete manual](docs/pdf/ifrs18-manual-en.pdf) (English) · [دليل المستخدم](docs/pdf/ifrs18-user-guide-ar.pdf) (Arabic)

| Guide | For |
|---|---|
| [Setup guide](docs/setup-guide.md) | Accountants who configure the app |
| [User guide](docs/user-guide.md) · [دليل المستخدم](docs/user-guide.ar.md) | Everyone who prepares or reads the statements |
| [Transition guide](docs/transition-guide.md) | Preparing 2026 comparatives and the first IFRS 18 statements |
| [Requirement matrix](docs/requirement-matrix.md) | Auditors: which paragraph is covered, and how |
| [Technical reference](docs/technical-reference.md) | Developers |
| [Testing](docs/testing.md) | Developers and evaluators |
| [Support](docs/support.md) · [Privacy](docs/privacy.md) · [Terms](docs/terms.md) | Everyone |

## Development

```bash
python -m unittest ifrs18.tests.test_engine ifrs18.tests.test_structure ifrs18.tests.test_review   # needs no site
bench --site <test site> run-tests --app ifrs18                            # full suite
```

## Licence and trademark

GNU General Public License v3. See [license.txt](license.txt).

This is an independent project. It is not affiliated with, endorsed by or approved by the IFRS Foundation. "IFRS"
is a trademark of the IFRS Foundation. The documents describe requirements in their own words and do not reproduce
the standard. Use the official text for accounting decisions.
