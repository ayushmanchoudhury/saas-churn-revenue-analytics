-- =============================================================================
-- RavenStack SaaS Analytics — Churn Analysis
-- Target:  PostgreSQL 14+
-- Purpose: Multi-dimensional churn analysis covering:
--          1. Monthly logo churn rate and revenue churn rate
--          2. Churn by reason code
--          3. Churn by industry and plan tier
--          4. Reactivation tracking
--          5. Refund exposure
-- =============================================================================

-- ── 1. Monthly Logo Churn Rate ────────────────────────────────────────────────
-- Logo churn = accounts lost / accounts active at start of month

WITH monthly_active_start AS (
    -- Count distinct accounts with an active paid subscription at month start
    SELECT
        DATE_TRUNC('month', gs)::DATE AS month_start,
        COUNT(DISTINCT s.account_id)  AS active_at_start
    FROM GENERATE_SERIES(
        (SELECT DATE_TRUNC('month', MIN(start_date)) FROM subscriptions WHERE is_trial = FALSE),
        (SELECT DATE_TRUNC('month', MAX(COALESCE(end_date, CURRENT_DATE))) FROM subscriptions WHERE is_trial = FALSE),
        INTERVAL '1 month'
    ) gs
    JOIN subscriptions s
        ON s.is_trial = FALSE
        AND s.mrr_amount > 0
        AND s.start_date < gs::DATE
        AND (s.end_date IS NULL OR s.end_date >= gs::DATE)
    GROUP BY DATE_TRUNC('month', gs)::DATE
),

monthly_churns AS (
    SELECT
        DATE_TRUNC('month', churn_date)::DATE AS month_start,
        COUNT(*)                               AS churned_count,
        COUNT(*) FILTER (WHERE is_reactivation = TRUE)  AS reactivations,
        SUM(refund_amount_usd)                 AS total_refunds,
        AVG(refund_amount_usd)
            FILTER (WHERE refund_amount_usd > 0)        AS avg_refund_when_given
    FROM churn_events
    GROUP BY DATE_TRUNC('month', churn_date)::DATE
),

monthly_churn_mrr AS (
    SELECT
        DATE_TRUNC('month', ce.churn_date)::DATE AS month_start,
        SUM(s.mrr_amount)                        AS churned_mrr
    FROM churn_events ce
    JOIN subscriptions s
        ON s.account_id = ce.account_id
        AND s.churn_flag = TRUE
        AND s.is_trial = FALSE
    GROUP BY DATE_TRUNC('month', ce.churn_date)::DATE
),

monthly_starting_mrr AS (
    SELECT
        DATE_TRUNC('month', gs)::DATE AS month_start,
        COALESCE(SUM(s.mrr_amount), 0) AS starting_mrr
    FROM GENERATE_SERIES(
        (SELECT DATE_TRUNC('month', MIN(start_date)) FROM subscriptions WHERE is_trial = FALSE),
        (SELECT DATE_TRUNC('month', MAX(COALESCE(end_date, CURRENT_DATE))) FROM subscriptions WHERE is_trial = FALSE),
        INTERVAL '1 month'
    ) gs
    LEFT JOIN subscriptions s
        ON s.is_trial = FALSE AND s.mrr_amount > 0
        AND s.start_date < gs::DATE
        AND (s.end_date IS NULL OR s.end_date >= gs::DATE)
    GROUP BY DATE_TRUNC('month', gs)::DATE
)

SELECT
    mc.month_start                                                        AS month,
    COALESCE(mas.active_at_start, 0)                                      AS active_accounts_start,
    mc.churned_count                                                       AS churned_logos,
    COALESCE(mc.reactivations, 0)                                          AS reactivations,
    ROUND(100.0 * mc.churned_count
        / NULLIF(mas.active_at_start, 0),                             2)  AS logo_churn_rate_pct,
    ROUND(COALESCE(mcm.churned_mrr, 0),                               2)  AS churned_mrr,
    ROUND(msm.starting_mrr,                                           2)  AS starting_mrr,
    ROUND(100.0 * COALESCE(mcm.churned_mrr, 0)
        / NULLIF(msm.starting_mrr, 0),                                2)  AS revenue_churn_rate_pct,
    ROUND(COALESCE(mc.total_refunds, 0),                              2)  AS total_refunds,
    ROUND(COALESCE(mc.avg_refund_when_given, 0),                      2)  AS avg_refund_when_given
FROM monthly_churns          mc
LEFT JOIN monthly_active_start mas ON mas.month_start = mc.month_start
LEFT JOIN monthly_churn_mrr    mcm ON mcm.month_start = mc.month_start
LEFT JOIN monthly_starting_mrr msm ON msm.month_start = mc.month_start
ORDER BY mc.month_start;


-- ── 2. Churn by Reason Code ───────────────────────────────────────────────────

SELECT
    ce.reason_code,
    COUNT(*)                                           AS churn_count,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS pct_of_total,
    ROUND(AVG(s.mrr_amount), 2)                        AS avg_mrr_lost,
    SUM(s.mrr_amount)                                  AS total_mrr_lost,
    ROUND(AVG(ce.refund_amount_usd), 2)                AS avg_refund,
    COUNT(*) FILTER (WHERE ce.is_reactivation)         AS reactivations
FROM churn_events ce
LEFT JOIN subscriptions s
    ON s.account_id = ce.account_id
    AND s.churn_flag = TRUE
    AND s.is_trial = FALSE
GROUP BY ce.reason_code
ORDER BY churn_count DESC;


-- ── 3. Churn by Industry ──────────────────────────────────────────────────────

SELECT
    a.industry,
    COUNT(DISTINCT a.account_id)                                              AS total_accounts,
    COUNT(DISTINCT ce.account_id)                                             AS churned_accounts,
    ROUND(100.0 * COUNT(DISTINCT ce.account_id)
        / NULLIF(COUNT(DISTINCT a.account_id), 0),                        2) AS churn_rate_pct,
    ROUND(AVG(s.mrr_amount), 2)                                               AS avg_mrr_at_churn,
    ROUND(SUM(s.mrr_amount) / NULLIF(COUNT(DISTINCT ce.account_id), 0), 2)   AS avg_arr_lost
FROM accounts a
LEFT JOIN churn_events ce ON ce.account_id = a.account_id
LEFT JOIN subscriptions s
    ON s.account_id = ce.account_id
    AND s.churn_flag = TRUE
    AND s.is_trial = FALSE
GROUP BY a.industry
ORDER BY churn_rate_pct DESC NULLS LAST;


-- ── 4. Churn by Plan Tier ─────────────────────────────────────────────────────

SELECT
    a.plan_tier,
    COUNT(DISTINCT a.account_id)                                             AS total_accounts,
    COUNT(DISTINCT ce.account_id)                                            AS churned_accounts,
    ROUND(100.0 * COUNT(DISTINCT ce.account_id)
        / NULLIF(COUNT(DISTINCT a.account_id), 0),                       2) AS churn_rate_pct,
    ROUND(AVG(s.mrr_amount), 2)                                              AS avg_mrr_at_churn,
    COUNT(*) FILTER (WHERE ce.preceding_downgrade_flag = TRUE)               AS preceded_by_downgrade,
    COUNT(*) FILTER (WHERE ce.preceding_upgrade_flag = TRUE)                 AS preceded_by_upgrade
FROM accounts a
LEFT JOIN churn_events ce ON ce.account_id = a.account_id
LEFT JOIN subscriptions s
    ON s.account_id = ce.account_id
    AND s.churn_flag = TRUE
    AND s.is_trial = FALSE
GROUP BY a.plan_tier
ORDER BY churn_rate_pct DESC NULLS LAST;


-- ── 5. Top 20 Highest-Value Churned Accounts ─────────────────────────────────

SELECT
    a.account_id,
    a.account_name,
    a.industry,
    a.plan_tier,
    a.country,
    ce.churn_date,
    ce.reason_code,
    ce.feedback_text,
    s.mrr_amount                           AS mrr_at_churn,
    s.arr_amount                           AS arr_at_churn,
    ce.refund_amount_usd,
    ce.is_reactivation
FROM churn_events ce
JOIN accounts a ON a.account_id = ce.account_id
JOIN subscriptions s
    ON s.account_id = ce.account_id
    AND s.churn_flag = TRUE
    AND s.is_trial = FALSE
ORDER BY s.mrr_amount DESC
LIMIT 20;
