# User guide

For people who prepare, review or read the statements. Setup is covered in the [setup guide](setup-guide.md).

## Open a statement

Open the **IFRS 18** workspace and choose a report.

| Filter | Use |
|---|---|
| Company, From Date, To Date | The reporting period |
| Columns | Whole Period, or yearly, half-yearly, quarterly or monthly columns. Not available on every report |
| Comparative Years | 0 to 4 earlier years. A report can show up to 24 columns |
| Finance Book | Works as in ERPNext's own statements |
| Cost Center, Project | On profit or loss, expenses by nature and performance measures only |
| Show Accounts | Lists the accounts under each line |
| Use Unapproved Mappings | On while you prepare. Turn it off for final statements: accounts without an approved mapping then show as unmapped |

Read the notes above the figures first. They list everything that limits what the figures can be used for. Select an account name
to open it in the General Ledger.

Income is positive and expenses are negative in the statement of profit or loss.

## Read the statement of profit or loss

| Section | Contains |
|---|---|
| Operating | Everything not in another category, including unusual items. This is the residual category |
| Investing | Associates and joint ventures, interest on cash, and assets that earn a return on their own |
| Financing | Borrowing costs, and interest on leases, pensions and provisions |
| Income taxes | Income tax, and zakat if the profile says so |
| Discontinued operations | Results of discontinued operations |

Subtotals: operating profit, profit before financing and income taxes, profit before income taxes, and profit or loss.
Gross profit and operating profit before depreciation, amortisation and impairments are optional.

The categories are not the same as the sections of the cash flow statement. The purchase of a machine is an investing cash
flow, while its depreciation is an operating expense.

## Month-end or year-end routine

1. Post the period in ERPNext as usual.
2. Run **Suggest Mappings** if accounts were added, and approve the drafts.
3. Open **Readiness and Exceptions** and clear the high-severity rows.
4. Enter reclassifications and, for a group, eliminations.
5. Review the statements with **Use Unapproved Mappings** turned off.
6. Create a snapshot of each statement you issue.
7. Export or print.

## Reclassify an amount

Use **IFRS 18 Reclassification** when an account holds two different things, or an item needs another line for this
report only. Nothing is posted to the ledger.

Example: 12,000 of interest on end-of-service benefits was posted to salaries.

| From Line | To Line | Amount |
|---|---|---|
| Employee benefits expense | Net interest on defined benefit obligations | -12,000 |

Enter amounts as they appear on the statement, so expenses are negative. Both lines must belong to the same statement. Use
a separate row for the cash flow statement or the statement of financial position if they are affected too.

An entry counts only in periods that contain its posting date. A balance sheet reclassification that still applies next
year needs a new entry next year. Reclassifications are left out when a cost center or project filter is active.

## Performance measures

A management-defined performance measure is a subtotal of income and expenses that you use in public communication, such
as "adjusted operating profit", and that is not already specified by IFRS.

Create an **IFRS 18 Performance Measure**, choose the most comparable subtotal and add the items the measure leaves out.

| Basis | Takes |
|---|---|
| Account | The full amount of one account in the period |
| Line Item | The full amount of one line |
| Fixed Amount | The amount you enter, in the period that contains its date. Enter an expense as negative |

For each item, set the tax method and any share that belongs to non-controlling interests. Explain a new, changed or
stopped measure in **Changes From the Previous Period**. The report prints the required statement that measures of other
companies may not be comparable.

A measure can only leave out items that are part of its starting subtotal. The report names any item that is not.

A manual tax effect on an Account or Line Item row applies to the current period only.

## Consolidated statements

Open a consolidated report for a **group company**. It shows one column for each company, eliminations, the group total and
the group total for comparative years.

1. Each company needs its own approved mappings.
2. All companies must use the same currency.
3. Create an **IFRS 18 Elimination** for the parent: intercompany sales, balances, unrealised profit, the investment
   against the subsidiary's equity, and non-controlling interests. Debits must equal credits.
4. Enter the profit attributable to non-controlling interests on the elimination.

An elimination counts only in periods that contain its date. Repeat continuing entries, such as the investment elimination, in
every reporting period, including comparatives. Without submitted eliminations, the report states that it is a
combination and not a consolidation.

If the parent company also holds postings of its own, it appears as one of the columns.

## Freeze an issued statement

Create an **IFRS 18 Statement Snapshot**, choose the report and dates, and submit it. Submission is blocked while any
account in use has no approved mapping.

A weekly job compares up to 20 snapshots with the ledger, oldest check first. If a figure changed, the status becomes
**Ledger Changed** and a high-severity row appears in the readiness report. Use **Compare With Ledger** to compare
immediately.

A changed mapping, profile or function rule also triggers the status if it changes the figures.

## Export and print

**Export Full Pack** downloads one Excel file with nine sheets: every single-company report. You need export
permission on GL Entry. **Print** or **PDF** in the report menu uses the statement layout.

## Common questions

**Why does operating profit differ from ERPNext's report?** ERPNext's Profit and Loss Statement does not have IFRS 18
categories. The final profit should be equal for the same period and finance book. If it is not, open the readiness
report.

**Why is there a red "Unmapped" line?** An account has no mapping, or its mapping is not approved and the filter excludes
drafts.

**Why does the statement of financial position show "Profit or loss not yet closed"?** The year has not been closed with a
Period Closing Voucher. This line keeps the statement balanced.

**Why is an exchange difference in operating?** The voucher had more than one possible cause. Reclassify it if it is
material.

**Why did a subtotal disappear?** The company lends to customers and presents unrelated borrowings in operating. The standard does
not allow the subtotal in that case.
