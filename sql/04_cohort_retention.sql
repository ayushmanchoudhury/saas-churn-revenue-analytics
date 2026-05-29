-- =============================================================================
-- RavenStack SaaS Analytics — Cohort Retention Analysis
-- Target:  PostgreSQL 14+
-- Purpose: Monthly cohort retention table showing what % of accounts
--          from each signup cohort remain active N months later.
--          Also computes average retention curve across all cohorts.
-- =============================================================================

WITH

-- ── Cohort assignment ─────────────────────────────────────────────────────────
-- Each account's cohort = month of their FIRST paid subscription
cohort_map AS (
    SELECT
        account_id,
        DATE_TRUNC('month', MIN(start_date))::DATE AS cohort_month
    FROM subscriptions
    WHERE is_trial = FALSE AND mrr_amount > 0
    GROUP BY account_id
),

-- ── Month spine ───────────────────────────────────────────────────────────────
calendar AS (
    SELECT DISTINCT
        DATE_TRUNC('month', start_date)::DATE AS month_start
    FROM subscriptions
    WHERE is_trial = FALSE
),

-- ── Active accounts per month ─────────────────────────────────────────────────
-- An account is "active" in month M if they have a paid sub that spans month M
account_active_months AS (
    SELECT DISTINCT
        s.account_id,
        c.month_start AS active_month
    FROM subscriptions s
    JOIN calendar c
        ON c.month_start >= DATE_TRUNC('month', s.start_date)::DATE
        AND c.month_start <= DATE_TRUNC('month', COALESCE(s.end_date, CURRENT_DATE))::DATE
    WHERE s.is_trial = FALSE AND s.mrr_amount > 0
),

-- ── Cohort + active month join ────────────────────────────────────────────────
cohort_activity AS (
    SELECT
        cm.cohort_month,
        aam.active_month,
        aam.account_id,
        -- Month offset: 0 = cohort month itself, 1 = one month later, etc.
        (DATE_PART('year',  aam.active_month) - DATE_PART('year',  cm.cohort_month)) * 12
        + (DATE_PART('month', aam.active_month) - DATE_PART('month', cm.cohort_month))
            AS period_number
    FROM account_active_months aam
    JOIN cohort_map cm ON cm.account_id = aam.account_id
    WHERE aam.active_month >= cm.cohort_month
),

-- ── Cohort sizes ──────────────────────────────────────────────────────────────
cohort_sizes AS (
    SELECT
        cohort_month,
        COUNT(DISTINCT account_id) AS cohort_size
    FROM cohort_map
    GROUP BY cohort_month
),

-- ── Retained counts per cohort × period ──────────────────────────────────────
cohort_retention_raw AS (
    SELECT
        cohort_month,
        period_number,
        COUNT(DISTINCT account_id) AS retained_accounts
    FROM cohort_activity
    GROUP BY cohort_month, period_number
)

-- ── Final retention table ─────────────────────────────────────────────────────
SELECT
    r.cohort_month,
    cs.cohort_size,
    r.period_number,
    r.retained_accounts,
    ROUND(100.0 * r.retained_accounts / cs.cohort_size, 2) AS retention_rate_pct,

    -- Revenue proxy: average MRR of retained accounts at this period
    ROUND(
        AVG(s.mrr_amount) OVER (
            PARTITION BY r.cohort_month, r.period_number
        ),
    2) AS avg_mrr_retained

FROM cohort_retention_raw r
JOIN cohort_sizes cs ON cs.cohort_month = r.cohort_month
LEFT JOIN LATERAL (
    SELECT s2.account_id, s2.mrr_amount
    FROM subscriptions s2
    WHERE s2.is_trial = FALSE AND s2.mrr_amount > 0
      AND DATE_TRUNC('month', s2.start_date) = r.cohort_month
    LIMIT 1
) s ON TRUE
ORDER BY r.cohort_month, r.period_number;


-- ── Average retention curve (across all cohorts) ──────────────────────────────

WITH cohort_map AS (
    SELECT account_id, DATE_TRUNC('month', MIN(start_date))::DATE AS cohort_month
    FROM subscriptions WHERE is_trial = FALSE AND mrr_amount > 0
    GROUP BY account_id
),
cohort_sizes AS (
    SELECT cohort_month, COUNT(*) AS cohort_size FROM cohort_map GROUP BY cohort_month
),
calendar AS (
    SELECT DISTINCT DATE_TRUNC('month', start_date)::DATE AS month_start
    FROM subscriptions WHERE is_trial = FALSE
),
account_active_months AS (
    SELECT DISTINCT s.account_id, c.month_start AS active_month
    FROM subscriptions s
    JOIN calendar c
        ON c.month_start >= DATE_TRUNC('month', s.start_date)::DATE
        AND c.month_start <= DATE_TRUNC('month', COALESCE(s.end_date, CURRENT_DATE))::DATE
    WHERE s.is_trial = FALSE AND s.mrr_amount > 0
),
cohort_activity AS (
    SELECT
        cm.cohort_month, aam.active_month, aam.account_id,
        (DATE_PART('year',  aam.active_month) - DATE_PART('year',  cm.cohort_month)) * 12
        + (DATE_PART('month', aam.active_month) - DATE_PART('month', cm.cohort_month)) AS period_number
    FROM account_active_months aam
    JOIN cohort_map cm ON cm.account_id = aam.account_id
    WHERE aam.active_month >= cm.cohort_month
),
by_period AS (
    SELECT
        ca.period_number,
        SUM(ca_cnt.retained)       AS total_retained,
        SUM(cs.cohort_size)        AS total_cohort
    FROM cohort_activity ca
    JOIN cohort_sizes cs ON cs.cohort_month = ca.cohort_month
    JOIN (
        SELECT cohort_month, period_number, COUNT(DISTINCT account_id) AS retained
        FROM cohort_activity
        GROUP BY cohort_month, period_number
    ) ca_cnt ON ca_cnt.cohort_month = ca.cohort_month AND ca_cnt.period_number = ca.period_number
    GROUP BY ca.period_number
)
SELECT
    period_number                                          AS month_offset,
    ROUND(100.0 * total_retained / NULLIF(total_cohort, 0), 2) AS avg_retention_rate_pct
FROM by_period
ORDER BY period_number;
