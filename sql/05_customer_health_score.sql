-- =============================================================================
-- RavenStack SaaS Analytics — Customer Health Score
-- Target:  PostgreSQL 14+
-- Purpose: Composite health score (0–100) per active account,
--          built from 4 signal groups:
--            Usage     (0–40 pts): recency, frequency, breadth, errors
--            Support   (0–25 pts): ticket load, escalations, CSAT
--            Contract  (0–20 pts): MRR, auto-renew, upgrade/downgrade history
--            Engagement(0–15 pts): beta adoption, session depth
--
--          Tier mapping:
--            Healthy  75–100
--            Neutral  50–74
--            At-Risk  25–49
--            Critical  0–24
-- =============================================================================

WITH

-- ── Reference date (latest subscription start used as "today") ────────────────
ref AS (SELECT MAX(start_date) AS today FROM subscriptions WHERE is_trial = FALSE),

-- ── Usage signals per account (via subscription → feature_usage) ──────────────
usage_signals AS (
    SELECT
        s.account_id,
        COUNT(fu.usage_id)                                              AS total_events,
        COUNT(DISTINCT fu.feature_name)                                 AS unique_features,
        MAX(fu.usage_date)                                              AS last_usage_date,
        (SELECT today FROM ref) - MAX(fu.usage_date)                   AS days_since_usage,
        SUM(fu.usage_count)                                             AS total_usage_count,
        AVG(fu.usage_duration_secs)                                     AS avg_session_secs,
        SUM(CASE WHEN fu.is_beta_feature THEN 1 ELSE 0 END)            AS beta_events,
        SUM(fu.error_count)                                             AS total_errors,
        -- Recent 90-day events
        COUNT(fu.usage_id) FILTER (
            WHERE fu.usage_date >= (SELECT today FROM ref) - 90
        )                                                               AS recent_90d_events
    FROM subscriptions s
    LEFT JOIN feature_usage fu ON fu.subscription_id = s.subscription_id
    WHERE s.is_trial = FALSE
    GROUP BY s.account_id
),

-- ── Support signals per account ───────────────────────────────────────────────
support_signals AS (
    SELECT
        account_id,
        COUNT(*)                                                        AS total_tickets,
        AVG(satisfaction_score)                                         AS avg_csat,
        SUM(CASE WHEN escalation_flag THEN 1 ELSE 0 END)               AS escalations,
        SUM(CASE WHEN priority IN ('high','urgent') THEN 1 ELSE 0 END) AS high_priority_tickets,
        AVG(resolution_time_hours)                                      AS avg_resolution_hrs
    FROM support_tickets
    GROUP BY account_id
),

-- ── Contract signals per account ──────────────────────────────────────────────
contract_signals AS (
    SELECT
        account_id,
        MAX(mrr_amount)                                                AS current_mrr,
        BOOL_OR(auto_renew_flag)                                       AS has_auto_renew,
        BOOL_OR(upgrade_flag)                                          AS has_upgraded,
        BOOL_OR(downgrade_flag)                                        AS has_downgraded,
        COUNT(*)                                                       AS sub_count,
        MAX(plan_tier)                                                 AS current_plan
    FROM subscriptions
    WHERE is_trial = FALSE AND mrr_amount > 0
    GROUP BY account_id
),

-- ── Raw scores before clamping ────────────────────────────────────────────────
raw_scores AS (
    SELECT
        a.account_id,
        a.account_name,
        a.plan_tier,
        a.industry,
        a.country,
        cs.current_mrr,
        cs.current_plan,

        -- Usage score: 0–40
        LEAST(40, GREATEST(0,
            LEAST(15, COALESCE(us.total_events,     0) / 50.0 * 15) +
            LEAST(10, COALESCE(us.unique_features,  0) / 10.0 * 10) +
            CASE
                WHEN COALESCE(us.days_since_usage, 999) <=  14 THEN 10
                WHEN COALESCE(us.days_since_usage, 999) <=  30 THEN  7
                WHEN COALESCE(us.days_since_usage, 999) <=  60 THEN  3
                ELSE 0
            END +
            LEAST(5, COALESCE(us.beta_events, 0) / 5.0 * 5)
        ))::NUMERIC(5,1)                                              AS usage_score,

        -- Support score: 0–25
        LEAST(25, GREATEST(0,
            25
            - LEAST(12, COALESCE(ss.total_tickets,    0) / 5.0 * 3)
            - LEAST( 8, COALESCE(ss.escalations,      0) * 4)
            + LEAST( 6, (COALESCE(ss.avg_csat, 3) - 3) * 2)
        ))::NUMERIC(5,1)                                              AS support_score,

        -- Contract score: 0–20
        LEAST(20, GREATEST(0,
            CASE WHEN COALESCE(cs.has_auto_renew, FALSE) THEN 8  ELSE 0 END +
            CASE WHEN COALESCE(cs.has_upgraded,   FALSE) THEN 7  ELSE 0 END +
            CASE WHEN COALESCE(cs.has_downgraded, FALSE) THEN -4 ELSE 0 END +
            LEAST(5, COALESCE(cs.current_mrr, 0) / 1000.0 * 5)
        ))::NUMERIC(5,1)                                              AS contract_score,

        -- Engagement score: 0–15
        LEAST(15, GREATEST(0,
            LEAST(8, COALESCE(us.beta_events, 0) / 3.0 * 8) +
            LEAST(7, (COALESCE(ss.avg_csat, 1) - 1) / 4.0 * 7)
        ))::NUMERIC(5,1)                                              AS engagement_score,

        -- Raw signals for transparency
        COALESCE(us.total_events,     0)                              AS total_events,
        COALESCE(us.unique_features,  0)                              AS unique_features,
        COALESCE(us.days_since_usage, 999)                            AS days_since_usage,
        COALESCE(us.recent_90d_events, 0)                             AS recent_90d_events,
        ROUND(COALESCE(ss.avg_csat,   0), 2)                         AS avg_csat,
        COALESCE(ss.total_tickets,    0)                              AS ticket_count,
        COALESCE(ss.escalations,      0)                              AS escalation_count,
        COALESCE(cs.has_auto_renew,   FALSE)                          AS has_auto_renew,
        COALESCE(cs.has_upgraded,     FALSE)                          AS has_upgraded,
        COALESCE(cs.has_downgraded,   FALSE)                          AS has_downgraded

    FROM accounts a
    LEFT JOIN usage_signals    us ON us.account_id = a.account_id
    LEFT JOIN support_signals  ss ON ss.account_id = a.account_id
    LEFT JOIN contract_signals cs ON cs.account_id = a.account_id
    WHERE a.churn_flag = FALSE
)

SELECT
    account_id,
    account_name,
    plan_tier,
    industry,
    country,
    current_mrr,
    current_plan,
    usage_score,
    support_score,
    contract_score,
    engagement_score,
    (usage_score + support_score + contract_score + engagement_score)::NUMERIC(5,1) AS health_score,
    CASE
        WHEN (usage_score + support_score + contract_score + engagement_score) >= 75 THEN 'Healthy'
        WHEN (usage_score + support_score + contract_score + engagement_score) >= 50 THEN 'Neutral'
        WHEN (usage_score + support_score + contract_score + engagement_score) >= 25 THEN 'At-Risk'
        ELSE 'Critical'
    END                                                                               AS health_tier,
    total_events,
    unique_features,
    days_since_usage,
    recent_90d_events,
    avg_csat,
    ticket_count,
    escalation_count,
    has_auto_renew,
    has_upgraded,
    has_downgraded
FROM raw_scores
ORDER BY health_score DESC;
