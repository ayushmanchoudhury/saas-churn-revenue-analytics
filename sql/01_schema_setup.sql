-- =============================================================================
-- RavenStack SaaS Analytics — Schema Setup
-- Target:  PostgreSQL 14+
-- Purpose: Create tables that mirror the 5 raw CSVs.
--          Run this once, then COPY/import the CSV data.
-- =============================================================================

-- Drop in reverse FK order for safe re-runs
DROP TABLE IF EXISTS feature_usage    CASCADE;
DROP TABLE IF EXISTS support_tickets  CASCADE;
DROP TABLE IF EXISTS churn_events     CASCADE;
DROP TABLE IF EXISTS subscriptions    CASCADE;
DROP TABLE IF EXISTS accounts         CASCADE;

-- ---------------------------------------------------------------------------
-- 1. accounts
-- ---------------------------------------------------------------------------
CREATE TABLE accounts (
    account_id      VARCHAR(20)  PRIMARY KEY,
    account_name    VARCHAR(100) NOT NULL,
    industry        VARCHAR(50),
    country         CHAR(2),
    signup_date     DATE,
    referral_source VARCHAR(50),
    plan_tier       VARCHAR(20),
    seats           INTEGER,
    is_trial        BOOLEAN      DEFAULT FALSE,
    churn_flag      BOOLEAN      DEFAULT FALSE
);

-- ---------------------------------------------------------------------------
-- 2. subscriptions
-- ---------------------------------------------------------------------------
CREATE TABLE subscriptions (
    subscription_id   VARCHAR(20)    PRIMARY KEY,
    account_id        VARCHAR(20)    NOT NULL REFERENCES accounts(account_id),
    start_date        DATE           NOT NULL,
    end_date          DATE,                          -- NULL = still active
    plan_tier         VARCHAR(20),
    seats             INTEGER,
    mrr_amount        NUMERIC(10, 2) DEFAULT 0,
    arr_amount        NUMERIC(10, 2) DEFAULT 0,
    is_trial          BOOLEAN        DEFAULT FALSE,
    upgrade_flag      BOOLEAN        DEFAULT FALSE,
    downgrade_flag    BOOLEAN        DEFAULT FALSE,
    churn_flag        BOOLEAN        DEFAULT FALSE,
    billing_frequency VARCHAR(10),                   -- 'monthly' | 'annual'
    auto_renew_flag   BOOLEAN        DEFAULT TRUE
);

CREATE INDEX idx_sub_account   ON subscriptions(account_id);
CREATE INDEX idx_sub_start     ON subscriptions(start_date);
CREATE INDEX idx_sub_end       ON subscriptions(end_date);
CREATE INDEX idx_sub_churn     ON subscriptions(churn_flag);

-- ---------------------------------------------------------------------------
-- 3. feature_usage
-- ---------------------------------------------------------------------------
CREATE TABLE feature_usage (
    usage_id              VARCHAR(20) PRIMARY KEY,
    subscription_id       VARCHAR(20) NOT NULL REFERENCES subscriptions(subscription_id),
    usage_date            DATE        NOT NULL,
    feature_name          VARCHAR(50),
    usage_count           INTEGER     DEFAULT 0,
    usage_duration_secs   INTEGER     DEFAULT 0,
    error_count           INTEGER     DEFAULT 0,
    is_beta_feature       BOOLEAN     DEFAULT FALSE
);

CREATE INDEX idx_fu_sub        ON feature_usage(subscription_id);
CREATE INDEX idx_fu_date       ON feature_usage(usage_date);
CREATE INDEX idx_fu_feature    ON feature_usage(feature_name);

-- ---------------------------------------------------------------------------
-- 4. support_tickets
-- ---------------------------------------------------------------------------
CREATE TABLE support_tickets (
    ticket_id                   VARCHAR(20)   PRIMARY KEY,
    account_id                  VARCHAR(20)   NOT NULL REFERENCES accounts(account_id),
    submitted_at                TIMESTAMP,
    closed_at                   TIMESTAMP,
    resolution_time_hours       NUMERIC(6, 2),
    priority                    VARCHAR(10),       -- low | medium | high | urgent
    first_response_time_minutes INTEGER,
    satisfaction_score          SMALLINT,          -- 1-5, nullable
    escalation_flag             BOOLEAN       DEFAULT FALSE
);

CREATE INDEX idx_st_account    ON support_tickets(account_id);
CREATE INDEX idx_st_submitted  ON support_tickets(submitted_at);

-- ---------------------------------------------------------------------------
-- 5. churn_events
-- ---------------------------------------------------------------------------
CREATE TABLE churn_events (
    churn_event_id           VARCHAR(20)   PRIMARY KEY,
    account_id               VARCHAR(20)   NOT NULL REFERENCES accounts(account_id),
    churn_date               DATE          NOT NULL,
    reason_code              VARCHAR(30),           -- pricing | support | features | budget | unknown
    refund_amount_usd        NUMERIC(8, 2) DEFAULT 0,
    preceding_upgrade_flag   BOOLEAN       DEFAULT FALSE,
    preceding_downgrade_flag BOOLEAN       DEFAULT FALSE,
    is_reactivation          BOOLEAN       DEFAULT FALSE,
    feedback_text            TEXT
);

CREATE INDEX idx_ce_account    ON churn_events(account_id);
CREATE INDEX idx_ce_date       ON churn_events(churn_date);
CREATE INDEX idx_ce_reason     ON churn_events(reason_code);

-- ---------------------------------------------------------------------------
-- Load data (adjust file paths as needed)
-- ---------------------------------------------------------------------------
-- \COPY accounts        FROM 'data/raw/ravenstack_accounts.csv'        CSV HEADER;
-- \COPY subscriptions   FROM 'data/raw/ravenstack_subscriptions.csv'   CSV HEADER;
-- \COPY feature_usage   FROM 'data/raw/ravenstack_feature_usage.csv'   CSV HEADER;
-- \COPY support_tickets FROM 'data/raw/ravenstack_support_tickets.csv' CSV HEADER;
-- \COPY churn_events    FROM 'data/raw/ravenstack_churn_events.csv'    CSV HEADER;
