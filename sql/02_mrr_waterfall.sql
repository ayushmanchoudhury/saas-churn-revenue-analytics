-- =============================================================================
-- RavenStack SaaS Analytics — Monthly MRR Waterfall
-- Target:  PostgreSQL 14+
--
-- Data quirk: when accounts change plans the synthetic data creates a new sub
-- row but leaves the old one open (null end_date). We resolve this by taking
-- the most-recent sub per account per month before summing MRR, otherwise
-- every account would be counted 7-10x.
-- =============================================================================

WITH

-- month spine
calendar AS (
    SELECT
        DATE_TRUNC('month', gs)::DATE                                      AS month_start,
        (DATE_TRUNC('month', gs) + INTERVAL '1 month - 1 day')::DATE      AS month_end
    FROM GENERATE_SERIES(
        (SELECT DATE_TRUNC('month', MIN(start_date)) FROM subscriptions WHERE is_trial = FALSE),
        (SELECT DATE_TRUNC('month', MAX(COALESCE(end_date, CURRENT_DATE))) FROM subscriptions WHERE is_trial = FALSE),
        INTERVAL '1 month'
    ) gs
),

-- paid subs only (no trials, no zero-MRR rows)
paid AS (
    SELECT * FROM subscriptions
    WHERE is_trial = FALSE AND mrr_amount > 0
),

-- one sub per account per month: the most recently started one
-- this eliminates double-counting from plan-change history rows
current_sub_per_account AS (
    SELECT DISTINCT ON (c.month_start, p.account_id)
        c.month_start,
        c.month_end,
        p.account_id,
        p.mrr_amount,
        p.start_date
    FROM calendar c
    JOIN paid p
        ON p.start_date   <= c.month_end
        AND COALESCE(p.end_date, '2099-12-31'::DATE) > c.month_start
    ORDER BY c.month_start, p.account_id, p.start_date DESC
),

-- MRR active at the START of each month (carried over from previous month)
starting_mrr AS (
    SELECT month_start, SUM(mrr_amount) AS starting_mrr
    FROM current_sub_per_account
    WHERE start_date < month_start   -- started before this month = not new
    GROUP BY month_start
),

-- MRR active at the END of each month
ending_mrr AS (
    SELECT month_start, SUM(mrr_amount) AS ending_mrr
    FROM current_sub_per_account
    GROUP BY month_start
),

-- new accounts: first time they appear in the monthly snapshot
new_mrr AS (
    SELECT
        cs.month_start,
        SUM(cs.mrr_amount) AS new_mrr
    FROM current_sub_per_account cs
    WHERE cs.start_date >= cs.month_start   -- sub started this month
      -- and they had no active sub in the prior month
      AND NOT EXISTS (
          SELECT 1
          FROM current_sub_per_account prior
          WHERE prior.account_id = cs.account_id
            AND prior.month_start = cs.month_start - INTERVAL '1 month'
      )
    GROUP BY cs.month_start
),

-- expansion: accounts whose current MRR is higher than the prior month
expansion_mrr AS (
    SELECT
        curr.month_start,
        SUM(curr.mrr_amount - prev.mrr_amount) AS expansion_mrr
    FROM current_sub_per_account curr
    JOIN current_sub_per_account prev
        ON  curr.account_id = prev.account_id
        AND prev.month_start = curr.month_start - INTERVAL '1 month'
    WHERE curr.mrr_amount > prev.mrr_amount
    GROUP BY curr.month_start
),

-- contraction: accounts whose current MRR is lower than prior month (still paying)
contraction_mrr AS (
    SELECT
        curr.month_start,
        SUM(prev.mrr_amount - curr.mrr_amount) AS contraction_mrr
    FROM current_sub_per_account curr
    JOIN current_sub_per_account prev
        ON  curr.account_id = prev.account_id
        AND prev.month_start = curr.month_start - INTERVAL '1 month'
    WHERE curr.mrr_amount < prev.mrr_amount
    GROUP BY curr.month_start
),

-- churned accounts: had MRR last month, gone this month
churn_mrr AS (
    SELECT
        (prev.month_start + INTERVAL '1 month')::DATE AS month_start,
        SUM(prev.mrr_amount)                          AS churn_mrr
    FROM current_sub_per_account prev
    WHERE NOT EXISTS (
        SELECT 1
        FROM current_sub_per_account curr
        WHERE curr.account_id = prev.account_id
          AND curr.month_start = prev.month_start + INTERVAL '1 month'
    )
    GROUP BY (prev.month_start + INTERVAL '1 month')::DATE
)

SELECT
    c.month_start                                            AS month,

    ROUND(COALESCE(sm.starting_mrr,    0), 2)               AS starting_mrr,
    ROUND(COALESCE(nm.new_mrr,         0), 2)               AS new_mrr,
    ROUND(COALESCE(em.expansion_mrr,   0), 2)               AS expansion_mrr,
    ROUND(COALESCE(cm.contraction_mrr, 0), 2)               AS contraction_mrr,
    ROUND(COALESCE(chm.churn_mrr,      0), 2)               AS churn_mrr,
    ROUND(COALESCE(en.ending_mrr,      0), 2)               AS ending_mrr,

    -- net new = all movements combined
    ROUND(
        COALESCE(nm.new_mrr,0) + COALESCE(em.expansion_mrr,0)
        - COALESCE(cm.contraction_mrr,0) - COALESCE(chm.churn_mrr,0)
    , 2)                                                     AS net_new_mrr,

    -- should equal 0 if movements are complete
    ROUND(
        COALESCE(en.ending_mrr,0)
        - (COALESCE(sm.starting_mrr,0) + COALESCE(nm.new_mrr,0)
           + COALESCE(em.expansion_mrr,0) - COALESCE(cm.contraction_mrr,0)
           - COALESCE(chm.churn_mrr,0))
    , 2)                                                     AS reconciliation_diff,

    -- NRR: did existing customers pay more or less vs last month?
    ROUND(
        CASE WHEN COALESCE(sm.starting_mrr,0) = 0 THEN NULL
        ELSE 100.0 * (COALESCE(sm.starting_mrr,0) + COALESCE(em.expansion_mrr,0)
                      - COALESCE(cm.contraction_mrr,0) - COALESCE(chm.churn_mrr,0))
                   / sm.starting_mrr
        END, 2)                                              AS nrr_pct,

    -- GRR: retention ignoring expansion, capped at 100
    ROUND(
        CASE WHEN COALESCE(sm.starting_mrr,0) = 0 THEN NULL
        ELSE LEAST(100.0,
                   100.0 * (COALESCE(sm.starting_mrr,0) - COALESCE(cm.contraction_mrr,0)
                             - COALESCE(chm.churn_mrr,0))
                        / sm.starting_mrr)
        END, 2)                                              AS grr_pct

FROM calendar c
LEFT JOIN starting_mrr    sm  ON sm.month_start  = c.month_start
LEFT JOIN ending_mrr      en  ON en.month_start  = c.month_start
LEFT JOIN new_mrr         nm  ON nm.month_start  = c.month_start
LEFT JOIN expansion_mrr   em  ON em.month_start  = c.month_start
LEFT JOIN contraction_mrr cm  ON cm.month_start  = c.month_start
LEFT JOIN churn_mrr       chm ON chm.month_start = c.month_start
ORDER BY c.month_start;
