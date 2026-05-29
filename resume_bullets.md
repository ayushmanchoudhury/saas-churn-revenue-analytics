# Resume Bullets: RavenStack SaaS Analytics Portfolio Project

Pick 3-5 bullets based on the role you are targeting. All numbers are from actual script output.

---

## Analytics Engineer / Data Analyst

- Built an end-to-end SaaS analytics pipeline in Python (pandas, numpy, openpyxl) processing 33,100 raw records across 5 tables into 6 stakeholder-ready outputs: MRR waterfall, churn summary, cohort retention, customer health scores, disengagement alerts, and an executive KPI table.

- Identified and resolved two data quality issues in a synthetic SaaS dataset: multiple open subscriptions per account (inflating MRR 9x to $10.2M) and churned accounts retaining open subscriptions (masking $109K in monthly churn MRR). After both fixes, the 24-month MRR waterfall reconciles to a $0.00 difference across every month.

- Designed a composite Customer Health Score (0-100) across 4 signal dimensions (feature usage, support load, contract history, engagement) for 390 active accounts. 33% of accounts scored At-Risk or Critical, identifying the accounts most likely to churn without CS intervention.

- Wrote 5 SQL scripts in PostgreSQL covering a monthly MRR waterfall (New / Expansion / Contraction / Churn), Net Revenue Retention, and Gross Revenue Retention across a 24-month analysis window. Trailing average NRR: 89.3%.

- Built a telemetry disengagement pipeline classifying 390 active accounts into Red / Orange / Yellow / Green tiers based on usage recency and quarter-over-quarter trend. Flagged 53 accounts representing $161K in at-risk MRR for CS prioritization.

- Generated a 7-sheet Excel workbook programmatically with openpyxl, including a cohort retention heatmap, conditional formatting, frozen headers, auto-filters, and 9 documented formulas (SUMIFS, COUNTIFS, XLOOKUP, INDEX/MATCH). No manual editing required after script execution.

---

## Customer Success / Revenue Operations

- Quantified churn drivers across 600 churn events: feature gaps were the #1 reason at 19%, followed by support issues and budget constraints both at 17.3%. This breakdown points toward a product adoption problem rather than a pricing objection, which changes how CS and Product should respond.

- Built a disengagement scoring model identifying accounts with more than 60 days of feature inactivity as an elevated-risk cohort. 53 accounts are currently in the Red/Orange tier, representing $161K in MRR at risk of cancellation.

- Identified that 10% of churn events (61 of 600) were reactivations, sizing the win-back opportunity at approximately $898K in potential ARR from an already-converted segment.

- Segmented 390 active accounts by health tier: 91 Healthy (23%), 169 Neutral (43%), 117 At-Risk (30%), 13 Critical (3%), giving CS a clear weekly prioritization queue.

---

## General (any data role)

- Delivered a full-stack analytics project spanning SQL (PostgreSQL), Python, and Excel, covering the complete workflow from raw data validation to executive reporting.

- Applied the core SaaS revenue metrics framework (MRR, ARR, NRR, GRR, Logo Churn, Cohort Retention, Customer Health) to a 500-account synthetic dataset, producing outputs for Finance, Customer Success, and Product audiences.

---

## LinkedIn Project Blurb

Built an end-to-end SaaS revenue analytics project covering MRR waterfall, customer health scoring, cohort retention, and disengagement alerting for a fictional B2B SaaS company (RavenStack). Stack: SQL (PostgreSQL), Python (pandas, openpyxl), Excel. Key findings: feature gaps drive 19% of churn, 53 accounts are flagged as disengaged with $161K in MRR at risk, and a trailing NRR of 89.3% shows that contraction slightly outpaces expansion. All outputs reproduce from raw CSVs with four Python scripts. Code and documentation on GitHub.

---

## 60-Second Interview Explanation

This project simulates the analytics work of a SaaS finance or customer success team. I started with five raw CSVs (accounts, subscriptions, feature usage, support tickets, and churn events) and built a full pipeline from validation through to stakeholder reporting.

The most interesting technical part was fixing two non-obvious data quality issues. First, when accounts changed plans, the data created a new subscription row but left the old one open, so most accounts had 7 to 10 simultaneously active subscriptions and total MRR looked like $10.2M. Second, churned accounts never disappeared from monthly snapshots because only one of their subscription rows had an end date, which made churn MRR look like $0 every month. Once both were fixed, the waterfall reconciled to $0.00 across all 24 months.

On the analytics side, I built a rule-based customer health score across four components and a disengagement pipeline that flags accounts going quiet using recency and trend signals. The main business findings: feature gaps are the #1 churn driver at 19%, 53 accounts with $161K in MRR are currently disengaged, and the 89.3% trailing NRR shows the business needs stronger expansion or better churn prevention to grow from its existing base.
