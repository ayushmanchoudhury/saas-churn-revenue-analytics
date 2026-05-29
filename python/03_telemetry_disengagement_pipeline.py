"""
Script 3 — flag accounts that are going quiet before they churn.
Usage recency + trend are the two main signals. Error rates were
too noisy (synthetic data quirk) so we skip them here.

Alert tiers:
  Red    — no usage ever, or silent > 90 days
  Orange — silent > 60 days OR usage dropped > 50% vs last quarter
  Yellow — silent > 30 days OR usage dropped > 25%
  Green  — all good
"""

import os
import pandas as pd
import numpy as np

RAW       = "data/raw"
PROCESSED = "data/processed"
os.makedirs(PROCESSED, exist_ok=True)


def _bools(s):
    return s.astype(str).str.strip().str.lower() == "true"


def load_data():
    acc = pd.read_csv(f"{RAW}/ravenstack_accounts.csv", parse_dates=["signup_date"])
    acc["churn_flag"] = _bools(acc["churn_flag"])
    acc["is_trial"]   = _bools(acc["is_trial"])

    sub = pd.read_csv(f"{RAW}/ravenstack_subscriptions.csv",
                      parse_dates=["start_date","end_date"])
    sub["is_trial"]   = _bools(sub["is_trial"])
    sub["churn_flag"] = _bools(sub["churn_flag"])
    sub["mrr_amount"] = pd.to_numeric(sub["mrr_amount"], errors="coerce").fillna(0)

    fu = pd.read_csv(f"{RAW}/ravenstack_feature_usage.csv", parse_dates=["usage_date"])
    fu["is_beta_feature"] = _bools(fu["is_beta_feature"])
    fu["error_count"]     = pd.to_numeric(fu["error_count"], errors="coerce").fillna(0).astype(int)

    return acc, sub, fu


def compute_signals(acc, sub, fu):
    ref_date = fu["usage_date"].max()

    sub_map = sub[["subscription_id","account_id"]].drop_duplicates()
    fu2 = fu.merge(sub_map, on="subscription_id", how="inner")

    # split into recent (last 90d) and prior (90-180d) windows for trend
    recent_start = ref_date - pd.Timedelta(days=90)
    prior_start  = ref_date - pd.Timedelta(days=180)

    overall = fu2.groupby("account_id").agg(
        total_events     = ("usage_id",          "count"),
        last_usage_date  = ("usage_date",          "max"),
        unique_features  = ("feature_name",       "nunique"),
        total_errors     = ("error_count",          "sum"),
        beta_events      = ("is_beta_feature",      "sum"),
        avg_session_secs = ("usage_duration_secs",  "mean"),
    ).reset_index()

    recent = (
        fu2[fu2["usage_date"] >= recent_start]
        .groupby("account_id")
        .agg(recent_events=("usage_id","count"), recent_features=("feature_name","nunique"))
        .reset_index()
    )

    prior = (
        fu2[(fu2["usage_date"] >= prior_start) & (fu2["usage_date"] < recent_start)]
        .groupby("account_id")
        .agg(prior_events=("usage_id","count"))
        .reset_index()
    )

    # total usage actions (sum of usage_count) — denominatr for a real error rate
    usage_actions = fu2.groupby("account_id").agg(
        total_usage_actions=("usage_count","sum")
    ).reset_index()

    # current MRR: latest active (null end_date) paid sub per account
    active_sub = sub[~sub["is_trial"] & (sub["mrr_amount"] > 0) & sub["end_date"].isna()]
    latest_mrr = (
        active_sub.sort_values("start_date")
        .groupby("account_id", as_index=False)
        .last()[["account_id","mrr_amount","plan_tier"]]
    )

    # active non-churned accounts only
    active_accts = acc[~acc["churn_flag"]][["account_id","account_name","plan_tier","industry","country"]]

    df = (
        active_accts
        .merge(overall,       on="account_id", how="left")
        .merge(recent,        on="account_id", how="left")
        .merge(prior,         on="account_id", how="left")
        .merge(usage_actions, on="account_id", how="left")
        .merge(latest_mrr[["account_id","mrr_amount"]], on="account_id", how="left")
    )

    df["total_events"]        = df["total_events"].fillna(0)
    df["unique_features"]     = df["unique_features"].fillna(0)
    df["recent_events"]       = df["recent_events"].fillna(0)
    df["prior_events"]        = df["prior_events"].fillna(0)
    df["total_errors"]        = df["total_errors"].fillna(0)
    df["beta_events"]         = df["beta_events"].fillna(0)
    df["total_usage_actions"] = df["total_usage_actions"].fillna(0)
    df["mrr_amount"]          = df["mrr_amount"].fillna(0)
    df["last_usage_date"]     = df["last_usage_date"].fillna(pd.Timestamp("2000-01-01"))

    df["days_since_usage"] = (ref_date - df["last_usage_date"]).dt.days

    # % change recent vs prior — NaN if account had zero prior events
    df["usage_trend_pct"] = np.where(
        df["prior_events"] > 0,
        ((df["recent_events"] - df["prior_events"]) / df["prior_events"] * 100).round(1),
        np.where(df["recent_events"] > 0, 100.0, np.nan),
    )

    # error rate using usage actions as denominator (not event row count)
    df["error_rate_per_100"] = np.where(
        df["total_usage_actions"] > 0,
        (df["total_errors"] / df["total_usage_actions"] * 100).round(2),
        0.0,
    )

    return df, ref_date


def alert_level(row):
    dsu   = row["days_since_usage"]
    trend = row["usage_trend_pct"]
    n     = row["total_events"]

    if n == 0 or dsu > 90:
        return "Red"
    if dsu > 60 or (not pd.isna(trend) and trend < -50):
        return "Orange"
    if dsu > 30 or (not pd.isna(trend) and trend < -25):
        return "Yellow"
    return "Green"


ACTIONS = {
    "Red":    "Immediate CSM call — schedule executive business review within 7 days.",
    "Orange": "Personalised outreach + offer product walkthrough / Q&A session.",
    "Yellow": "Automated nurture sequence + in-app re-engagement banner.",
    "Green":  "No action — include in standard monthly health review.",
}

SORT_ORDER = {"Red": 0, "Orange": 1, "Yellow": 2, "Green": 3}


def main():
    print()
    print("=" * 60)
    print("  RavenStack — disengagement pipeline")
    print("=" * 60)

    acc, sub, fu = load_data()
    df, ref_date = compute_signals(acc, sub, fu)

    df["alert_level"]        = df.apply(alert_level, axis=1)
    df["recommended_action"] = df["alert_level"].map(ACTIONS)
    df["sort_key"]           = df["alert_level"].map(SORT_ORDER)
    df = df.sort_values(["sort_key","mrr_amount"], ascending=[True,False]).drop(columns="sort_key")
    df["reference_date"] = ref_date.date()

    out_cols = [
        "account_id","account_name","plan_tier","industry","country",
        "mrr_amount","last_usage_date","days_since_usage",
        "total_events","unique_features","recent_events",
        "prior_events","usage_trend_pct","error_rate_per_100",
        "beta_events","avg_session_secs",
        "alert_level","recommended_action","reference_date",
    ]
    df[out_cols].to_csv(f"{PROCESSED}/disengagement_alerts.csv", index=False)
    print(f"\n  reference date  : {ref_date.date()}")
    print(f"  active accounts : {len(df):,}")

    dist = df["alert_level"].value_counts().reindex(["Red","Orange","Yellow","Green"]).fillna(0).astype(int)
    print("\n  alert distribution:")
    for level, n in dist.items():
        bar = "█" * int(n / len(df) * 40)
        print(f"    {level:<8} {n:>4} ({n/len(df)*100:>5.1f}%)  {bar}")

    at_risk_mrr = df[df["alert_level"].isin(["Red","Orange"])]["mrr_amount"].sum()
    print(f"\n  at-risk MRR (Red + Orange): ${at_risk_mrr:,.0f}")
    print()


if __name__ == "__main__":
    main()
