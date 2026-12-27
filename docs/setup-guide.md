# Setup guide

For the accountant who configures IFRS 18 for a company. Plan the judgements in step 2 with your auditor, because
they decide where most income and expenses appear.

## 1. Give people access

| Role | Can do |
|---|---|
| IFRS 18 Manager | Create and edit the setup. Cannot approve mappings or submit documents |
| IFRS 18 Reviewer | Approve mappings; submit and cancel reclassifications, eliminations and snapshots |
| Accounts Manager, Auditor | Read the setup and the reports |

The two IFRS 18 roles do not open the ledger by themselves. Each user also needs an ERPNext role with report access
to GL Entry, such as Accounts User or Accounts Manager. Company user permissions apply to every report and export.

If user permissions hide part of the ledger from someone, for example by cost center, that person's statements are
incomplete and each report says so. That person cannot open snapshots, notes or eliminations, or run the intercompany
matching. Prepare statements with a user who can see the whole company.

### Require a second person

Turn on **Another Person Must Approve** in the company profile, so that nobody can approve a mapping they prepared, or submit
a reclassification, elimination, note or snapshot they created or last changed. It is off by default. An IFRS 18 Manager can
turn it on, and only a System Manager can turn it off.

Company policies, function rules, performance measures and lines you add yourself have no approval step. When one of them
changes after the last review, the Compliance Check shows *Needs Your Judgement* next to the approval requirement. The last
review is the submitted Basis of Presentation note of the period or, without one, the latest mapping approval.

## 2. Create the company profile

Open **IFRS 18 Company Profile** and create one record for each company. For a group, the parent company's profile is
used for the consolidated reports, because main business activities are judged for the reporting entity as a whole.

### Use the guided setup

Select **Guided Setup** in the list or on the profile. It asks up to nine questions, such as "Does the company lend to customers
as a main business?", and shows figures from the last 12 months next to some of them.

It then lists a recommended policy for each answer, with the reason and the paragraph. Nothing is saved until you select
**Save to Profile**. The profile keeps every question, answer and reason, with the user and time, as evidence for your
auditor.

Choose *Not Sure* when you cannot answer yet. The app treats it as No, and the compliance check keeps showing it.

The rest of this section explains each choice for anyone who fills in the profile by hand.

### Main business activities

| Question | If yes, tick | Effect |
|---|---|---|
| Is investing in financial assets a main activity? | Invests in financial assets | Income from those assets, and from cash, moves to operating |
| Is investing in property a main activity? | Invests in property | Income and expenses of investment property move to operating |
| Is lending to customers a main activity? | Provides financing to customers | Interest on related borrowings moves to operating |

Most trading, manufacturing and contracting companies tick none. A company that sells goods on ordinary credit terms
does not lend as a main activity for that reason alone. Record your reasons in **Activity Evidence**.

The share of profit from associates and joint ventures under the equity method always stays in investing, whatever you
tick.

### Companies that lend to customers

- **Policy for borrowings and cash not related to customer financing.** Choose Financing or Operating.
  Choosing Operating removes the subtotal "profit before financing and income taxes", because the standard does not
  allow it in that case.
- **Cash relates to providing financing to customers.** Tick it if the cash supports the lending business.
- On each borrowing cost account, set **Relates to Customer Financing** in the mapping. If you cannot distinguish the
  borrowings, choose *Cannot Distinguish*. The cost then goes to operating.

### Other choices

| Field | Guidance |
|---|---|
| First Application Date | First day of the first annual period under IFRS 18, usually 1 January 2027. An earlier date marks early application, which must be disclosed |
| Expense Presentation | By Function shows cost of sales, selling and administrative lines. By Nature shows salaries, depreciation and similar lines. Mixed keeps the line chosen in each mapping |
| Foreign Exchange Differences | *Trace to Source* follows each voucher. *Operating* applies only where tracing needs undue cost or effort, and you must be able to support that |
| Zakat Treatment | *Income Taxes* shows zakat with income tax. *Operating* shows it inside operating profit. Agree the choice with your auditor |
| Statutory Tax Rate | Default for the tax effect of performance measure adjustments. Check it: the initial value is 20% |
| Interest and dividend cash flows | Leave on Automatic unless the company has one of the main activities above and you want another section |

## 3. Create draft mappings

Open the **IFRS 18 Account Mapping** list and select **Suggest Mappings**. The app drafts one mapping for each ledger account
without one. Approved mappings are never changed.

A suggestion uses this evidence:

1. **Earlier approvals.** A reviewer approved an account with the same name, in this company or another one you can read.
   Numbers and punctuation in the name are ignored. Three approvals in the same parent account also count.
2. **Name, account type and parent accounts.** An account type that contradicts the root type is ignored, for example an
   expense account typed as "Bank".
3. **Use in the last two years.** Examples: depreciation entries, stock vouchers or customer balances. At least 80% of the
   entries must agree. Accounts that only receive ordinary journals give no evidence.

When use contradicts the name, confidence drops to 50% and the reason names both. Approve one company first: the others then
start from its decisions.

| Confidence | Meaning |
|---|---|
| 90% and above | Approved before under the same name, or the name and other evidence agree |
| 70% to 89% | The name, a reliable account type, the account's group or its use matched |
| 50% to 69% | Matched through the parent account, the account type was wrong, or two signals disagree |
| Below 50% | No specific match, or only a broad parent group matched. Decide this one yourself |

High confidence is not approval. A clear name can still describe something unusual.

## 4. Review and approve

Sort by confidence, lowest first. For each mapping check:

1. **Line Item.** Where the account appears.
2. **Nature**, for operating expenses. It feeds the note on expenses by nature.
3. **Function**, when you present by function.
4. **IAS 1 Caption.** Where the account appeared in your last issued statements. Leave it empty to use the default.
5. **Cash Flow Line.** Leave it empty to use the default of the line item.
6. **Category of Exchange Differences**, for foreign currency balances with an unusual purpose.

To save time, map a **group account**. Every child without its own mapping inherits it. A suggested mapping on a child
still wins over its approved parent, so delete the child's draft when you want the child to inherit.

Changing the classification of an approved mapping returns it to Suggested.

### Accounts that need extra care

| Account | Check |
|---|---|
| Bank charges and bank commission | Fees for payment services are normally operating. Costs of borrowing belong in financing |
| Interest on leases, end-of-service obligations and provisions | Financing, even for a lender. If the interest is inside another account, use a reclassification |
| Interest income | Bank deposits go to interest on cash. Loans and bonds go to interest on other financial assets |
| Gain on sale of fixed assets | Operating |
| Right-of-use depreciation | Operating expense. Set its cash flow line to match how you record lease payments |
| Overdrafts | Usually borrowings, not negative cash. Follow your IAS 7 policy |
| Restricted cash and guarantee margins | May not be cash and cash equivalents |
| Inter-company and branch accounts | Current accounts between branches should clear. Map them deliberately |
| Discounts allowed | Usually reduce revenue |

## 5. Split expenses by function

Create an **IFRS 18 Function Rule** when one account serves several functions. Example: 70% of the Factory cost center
goes to cost of sales and 30% to administration.

When several rules fit, the most specific wins: account with cost center, then account, then cost center. A rule on a
parent cost center covers its children. Percentages must total 100.

## 6. Add your own line items

The standard lines cover common cases. Create an **IFRS 18 Line Item** when a more informative label is needed, for
example instead of "Other operating expenses". Set its category, order, nature or function, and cash flow line.

You can rename and reorder a standard line. Its classification is fixed, and an upgrade keeps your label and order.

## 7. Check readiness

Open **IFRS 18 Readiness and Exceptions**. Clear every **High** row. Decide on each **Medium** row. **Low** rows are
data quality notes.

Then open **IFRS 18 Compliance Check** to see which requirements still need work.
