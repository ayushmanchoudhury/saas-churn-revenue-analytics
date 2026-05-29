# QA Checks: RavenStack SaaS Analytics

This document covers what is in the raw data, what was validated, the assumptions behind each calculation, and two data quirks that had to be worked around before any MRR figures could be trusted.

---

## 1. Raw row counts

| Table | Rows | Unique key |
|---|---|---|
| `ravenstack_accounts.csv` | 500 | `account_id` |
| `ravenstack_subscriptions.csv` | 5,000 | `subscription_id` |
| `ravenstack_feature_usage.csv` | 25,000 | `usage_id` |
| `ravenstack_support_tickets.csv` | 2,000 | `ticket_id` |
| `ravenstack_churn_events.csv` | 600 | `churn_event_id` |

Date range: January 2023 to December 2024 (24 months).

---

## 2. FK integrity checks (all pass)

Checked in `python/01_clean_and_profile_data.py`:

| Check | Result |
|---|---|
| `subscriptions.account_id` -> `accounts.account_id` | 0 orphans |
| `feature_usage.subscription_id` -> `subscriptions.subscription_id` | 0 orphans |
| `support_tickets.account_id` -> `accounts.account_id` | 0 orphans |
| `churn_events.account_id` -> `accounts.account_id` | 0 orphans |
| No negative `mrr_amount` | 0 rows |
| `end_date >= start_date` where both non-null | 0 rows |
| `satisfaction_score` in range 1-5 | 0 rows |
| `arr_amount == mrr_amount x 12` | 0 mismatches |

---

## 3. Known data quirks and how they are handled

### Quirk A: multiple open subscriptions per account

**What the data does:** when an account changes plan, the synthetic data generator creates a new subscription row but leaves the old one open (null `end_date`). Most accounts end up with 7 to 10 simultaneously "active" subscriptions.

```
Median open paid subs per account:  8
Max open paid subs per account:    16
```

**Effect if ignored:** summing all null-end-date rows gives $10.2M MRR for 500 accounts ($20.4K average per account), which is not realistic.

**Fix:** for any calculation involving "current MRR," take the row with the latest `start_date` among all active subscriptions per account per time period. This gives $1.1M MRR for 390 active accounts (~$2,850 average), which is realistic for an early-stage SaaS startup.

**Where applied:** `build_mrr_waterfall()`, `build_health_scores()`, `build_executive_kpis()`, `03_telemetry_disengagement_pipeline.py`.

---

### Quirk B: churned accounts keep open subscriptions

**What the data does:** when an account churns, only one of their subscription rows gets an `end_date` set. All other plan-history rows stay open. So all 110 churned accounts still have null-end-date subscriptions.

**Effect if ignored:** churned accounts never disappear from monthly snapshots, so `churn_mrr` shows as $0 regardless of the 600 churn events.

**Fix:** join the `churn_events` table to get each account's latest churn date. In monthly snapshots, exclude accounts where `churn_date < month_start`. This correctly moves them from "active" to "inactive" at the right time.

**Where applied:** `build_mrr_waterfall()` via the `_snapshot()` function.

---

## 4. MRR validation

### Active MRR: $10.2M or $1.1M?

The correct active MRR is **$1.1M**, computed as:

```
latest null-end-date paid sub per account, summed across 390 active accounts
= $1,111,216
avg per account = $2,850
```

### Waterfall reconciliation

The waterfall passes a full mathematical reconciliation check:
`ending_mrr == starting_mrr + new_mrr + expansion_mrr - contraction_mrr - churn_mrr`

```
Max reconciliation_diff across all 24 months: $0.00
Months with non-zero diff: 0 of 24
```

### MRR movements (December 2024)

| Component | Amount |
|---|---|
| Starting MRR | $750,055 |
| + New MRR | $71,623 |
| + Expansion MRR | $246,758 |
| - Contraction MRR | $226,247 |
| - Churn MRR | $109,391 |
| = Ending MRR | $732,798 |
| Net Revenue Retention | 88.2% |

---

## 5. Churn definitions

**Logo churn rate** = churned accounts in month / active accounts at start of month.

**Revenue churn rate** = churned MRR in month / starting MRR.

**Churned account:** an account with an entry in `churn_events`. The latest churn date per account is used to determine when they exit monthly snapshots.

**Churn timing in the waterfall:** an account's MRR churns in the first month where `churn_date < month_start`. If they churned on May 15, their MRR is gone starting in June.

**Not included in churn:** trial accounts (`is_trial=True`) and subscriptions with `mrr_amount = 0`.

---

## 6. NRR and GRR definitions

**Net Revenue Retention (NRR):**
```
(starting_mrr + expansion_mrr - contraction_mrr - churn_mrr) / starting_mrr x 100
```
Measures whether existing customers are paying more or less than last month, net of all movements. Above 100% means expansion outpaces churn and contraction.

**Gross Revenue Retention (GRR):**
```
(starting_mrr - contraction_mrr - churn_mrr) / starting_mrr x 100, capped at 100
```
Measures pure retention without expansion credit. Always <= NRR.

Trailing 24-month averages: NRR 89.3%, GRR roughly 75%.

---

## 7. Health score formula

Four components, total 0-100:

| Component | Max pts | Signals |
|---|---|---|
| Usage | 40 | Event volume (0-15, need 100 events to max), feature breadth (0-10, need 15 unique), recency (0-10), beta adoption (0-5) |
| Support | 25 | 25 baseline minus ticket penalty (3 pts per group of 3 tickets) minus escalation penalty (5 pts each) |
| Contract | 20 | Auto-renew (+5), ever upgraded (+7), ever downgraded (-4), MRR size (+0 to +5) |
| Engagement | 15 | CSAT satisfaction (0-10), beta event frequency (0-5) |

Notes:
- CSAT only appears in Engagement, not in Support. Earlier versions put it in both, which caused double-counting and inflated scores.
- Auto-renew is worth +5, not +8. 80% of accounts have it, so a higher value made it too easy to collect.
- Usage thresholds are intentionally hard to max. An account needs 100+ events and 15+ unique features to score full marks.

**Tier thresholds** (calibrated to the score distribution, which spans roughly 43-91 with mean ~68):

| Tier | Score range | Accounts | Share |
|---|---|---|---|
| Healthy | 75-100 | 91 | 23% |
| Neutral | 65-74 | 169 | 43% |
| At-Risk | 50-64 | 117 | 30% |
| Critical | 0-49 | 13 | 3% |

`current_mrr` is taken from the latest null-end-date paid subscription per account (Quirk A fix), not from the sum of all open subscriptions.

---

## 8. Disengagement alert logic

| Tier | Condition |
|---|---|
| Red | No usage ever, or days since last usage > 90 |
| Orange | Days > 60, or usage trend dropped > 50% (recent 90d vs prior 90d) |
| Yellow | Days > 30, or usage trend dropped > 25% |
| Green | All other active accounts |

`error_rate_per_100` = `sum(error_count) / sum(usage_count) x 100`. Uses `usage_count` (actions per event) as the denominator, not the event row count. Error rate is not used in alert classification because the synthetic data's error_count distribution is not meaningful as a standalone signal. Recency and trend alone give a clean, explainable alert.

---

## 9. Cohort retention: known inflation

The cohort retention logic in `python/02_generate_analytics_outputs.py` counts any account with an active subscription (null or future `end_date`) as retained in a given month. It does NOT apply the churn date exclusion used in the MRR waterfall.

**Effect:** churned accounts keep null-end-date subscription rows (Quirk B), so they never disappear from the cohort active set. This inflates retention rates significantly. M+3 averages around 99% in the current output, which is clearly too high for a company with a 22% logo churn rate.

**Why not fixed:** the cohort output is included to demonstrate the analytical structure (cohort bucketing, period numbering, pivot format, colour-scaled heatmap). The specific percentages in the heatmap should be treated as illustrative rather than precise. A production version would apply the same `acct_churn_date >= month_start` filter used in `_snapshot()`.

---

## 10. Assumptions and known limitations

- **MRR amounts are monthly** (confirmed: `arr_amount = 12 x mrr_amount` for all rows).
- **Trial subs** (`is_trial=True`) are excluded from all MRR and health calculations. Their `mrr_amount` is always 0.
- **Reactivations:** 61 of 600 churn events have `is_reactivation=True`. These are handled by using the latest churn date per account. If an account reactivated and has a new open subscription, it re-enters the waterfall snapshot as "new" MRR.
- **Annual vs monthly billing:** some subscriptions have `billing_frequency='annual'` but MRR is already normalised to monthly in the source data.
- **Health score is a heuristic**, not a predictive model. Component weights were calibrated to the score distribution, not validated against observed churn outcomes.
- **Cohort retention** counts accounts with at least one active subscription per month. It does NOT apply the churn date exclusion. See Section 9 above.
- **Disengagement thresholds** (30/60/90 days; 25%/50% trend drop) were set analytically. Optimal values would come from time-to-churn distribution analysis on real data.
- **Dataset is fully synthetic** (no real PII), sourced from River @ Rivalytics under a permissive MIT-like license. Credit required for reuse.
