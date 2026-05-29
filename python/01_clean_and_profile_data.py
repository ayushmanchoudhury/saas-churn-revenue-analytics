"""
Script 1 — clean and profile the raw CSV files.
Run this first to sanity-check everything before any analytics.
"""

import os
import pandas as pd
import numpy as np

RAW       = "data/raw"
PROCESSED = "data/processed"
os.makedirs(PROCESSED, exist_ok=True)


# ── loaders ──────────────────────────────────────────────────────────────────

def _bools(series):
    # CSV stores True/False as strings in some pandas versions
    return series.astype(str).str.strip().str.lower() == "true"


def load_accounts():
    df = pd.read_csv(f"{RAW}/ravenstack_accounts.csv")
    df["signup_date"] = pd.to_datetime(df["signup_date"])
    df["is_trial"]    = _bools(df["is_trial"])
    df["churn_flag"]  = _bools(df["churn_flag"])
    return df


def load_subscriptions():
    df = pd.read_csv(f"{RAW}/ravenstack_subscriptions.csv")
    df["start_date"]  = pd.to_datetime(df["start_date"])
    df["end_date"]    = pd.to_datetime(df["end_date"])   # NaT = still open
    df["mrr_amount"]  = pd.to_numeric(df["mrr_amount"],  errors="coerce").fillna(0)
    df["arr_amount"]  = pd.to_numeric(df["arr_amount"],  errors="coerce").fillna(0)
    for col in ["is_trial","upgrade_flag","downgrade_flag","churn_flag","auto_renew_flag"]:
        df[col] = _bools(df[col])
    return df


def load_feature_usage():
    df = pd.read_csv(f"{RAW}/ravenstack_feature_usage.csv")
    df["usage_date"]      = pd.to_datetime(df["usage_date"])
    df["is_beta_feature"] = _bools(df["is_beta_feature"])
    df["error_count"]     = pd.to_numeric(df["error_count"], errors="coerce").fillna(0).astype(int)
    return df


def load_support_tickets():
    df = pd.read_csv(f"{RAW}/ravenstack_support_tickets.csv")
    df["submitted_at"]    = pd.to_datetime(df["submitted_at"])
    df["closed_at"]       = pd.to_datetime(df["closed_at"])
    df["escalation_flag"] = _bools(df["escalation_flag"])
    # satisfaction_score has ~41% nulls (no response) — leave as float
    df["satisfaction_score"] = pd.to_numeric(df["satisfaction_score"], errors="coerce")
    return df


def load_churn_events():
    df = pd.read_csv(f"{RAW}/ravenstack_churn_events.csv")
    df["churn_date"]        = pd.to_datetime(df["churn_date"])
    df["refund_amount_usd"] = pd.to_numeric(df["refund_amount_usd"], errors="coerce").fillna(0)
    for col in ["preceding_upgrade_flag","preceding_downgrade_flag","is_reactivation"]:
        df[col] = _bools(df[col])
    return df


def load_all():
    return (
        load_accounts(),
        load_subscriptions(),
        load_feature_usage(),
        load_support_tickets(),
        load_churn_events(),
    )


# ── profiler ─────────────────────────────────────────────────────────────────

def _line(label=""):
    if label:
        pad = (60 - len(label) - 2) // 2
        print("─" * pad + f" {label} " + "─" * pad)
    else:
        print("─" * 60)


def profile(name, df):
    _line(name)
    print(f"  rows: {len(df):,}   cols: {len(df.columns)}")
    nulls = df.isnull().sum()
    nulls = nulls[nulls > 0]
    if not nulls.empty:
        print("  nulls found:")
        for col, n in nulls.items():
            print(f"    {col:<35} {n:>5,} ({n/len(df)*100:.1f}%)")
    else:
        print("  no nulls")
    print()


# ── validation ────────────────────────────────────────────────────────────────

def validate(accounts, subscriptions, feature_usage, support_tickets, churn_events):
    _line("VALIDATION CHECKS")
    checks = []

    # FK checks
    orphan_subs = subscriptions[~subscriptions["account_id"].isin(accounts["account_id"])]
    checks.append(("sub → account FK",    len(orphan_subs) == 0, f"{len(orphan_subs)} orphans"))

    orphan_fu   = feature_usage[~feature_usage["subscription_id"].isin(subscriptions["subscription_id"])]
    checks.append(("usage → sub FK",      len(orphan_fu) == 0,   f"{len(orphan_fu)} orphans"))

    orphan_st   = support_tickets[~support_tickets["account_id"].isin(accounts["account_id"])]
    checks.append(("ticket → account FK", len(orphan_st) == 0,   f"{len(orphan_st)} orphans"))

    orphan_ce   = churn_events[~churn_events["account_id"].isin(accounts["account_id"])]
    checks.append(("churn → account FK",  len(orphan_ce) == 0,   f"{len(orphan_ce)} orphans"))

    # data sanity
    neg = subscriptions[subscriptions["mrr_amount"] < 0]
    checks.append(("no negative MRR",       len(neg) == 0,    f"{len(neg)} rows"))

    bad_dates = subscriptions[
        subscriptions["end_date"].notna() &
        (subscriptions["end_date"] < subscriptions["start_date"])
    ]
    checks.append(("end_date >= start_date", len(bad_dates) == 0, f"{len(bad_dates)} rows"))

    bad_csat = support_tickets[
        support_tickets["satisfaction_score"].notna() &
        ~support_tickets["satisfaction_score"].between(1, 5)
    ]
    checks.append(("CSAT in range 1–5", len(bad_csat) == 0, f"{len(bad_csat)} rows"))

    # arr = 12 × mrr for all paid rows
    paid = subscriptions[subscriptions["mrr_amount"] > 0]
    arr_mismatch = paid[paid["arr_amount"] != paid["mrr_amount"] * 12]
    checks.append(("arr = 12 × mrr", len(arr_mismatch) == 0, f"{len(arr_mismatch)} mismatches"))

    for label, ok, detail in checks:
        print(f"  [{'PASS' if ok else 'FAIL'}] {'✓' if ok else '✗'} {label:<45} {detail}")

    failed = sum(1 for _, ok, _ in checks if not ok)
    print(f"\n  {len(checks) - failed}/{len(checks)} passed")
    _line()
    return failed == 0


# ── business summary ──────────────────────────────────────────────────────────

def summarise(accounts, subscriptions, feature_usage, support_tickets, churn_events):
    _line("BUSINESS SNAPSHOT")
    paid = subscriptions[~subscriptions["is_trial"] & (subscriptions["mrr_amount"] > 0)]

    # correct MRR: one sub per account (latest), not sum of all open subs
    active_accts = accounts[~accounts["churn_flag"]]["account_id"]
    active_paid  = paid[paid["account_id"].isin(active_accts) & paid["end_date"].isna()]
    current_mrr  = (
        active_paid.sort_values("start_date")
        .groupby("account_id")["mrr_amount"].last()
        .sum()
    )

    print(f"  {'accounts total':<35} {len(accounts):>8,}")
    print(f"  {'churned accounts':<35} {accounts['churn_flag'].sum():>8,} ({accounts['churn_flag'].mean()*100:.1f}%)")
    print(f"  {'subscription rows':<35} {len(subscriptions):>8,}")
    print(f"  {'active MRR (latest sub / account)':<35} ${current_mrr:>10,.0f}")
    print(f"  {'active ARR proxy (×12)':<35} ${current_mrr*12:>10,.0f}")
    print(f"  {'churn events':<35} {len(churn_events):>8,}")
    print(f"  {'reactivations':<35} {churn_events['is_reactivation'].sum():>8,}")
    print(f"  {'unique features used':<35} {feature_usage['feature_name'].nunique():>8,}")
    print(f"  {'support tickets':<35} {len(support_tickets):>8,}")
    print(f"  {'avg CSAT (rated only)':<35} {support_tickets['satisfaction_score'].mean():>8.2f}")
    print(f"  {'escalation rate':<35} {support_tickets['escalation_flag'].mean()*100:>7.1f}%")

    print(f"\n  date range:")
    print(f"    subs: {subscriptions['start_date'].min().date()} → {subscriptions['start_date'].max().date()}")
    print(f"    churns: {churn_events['churn_date'].min().date()} → {churn_events['churn_date'].max().date()}")

    print(f"\n  plan mix:")
    for tier, n in accounts["plan_tier"].value_counts().items():
        print(f"    {tier:<15} {n:>4} ({n/len(accounts)*100:.1f}%)")

    print(f"\n  churn reasons:")
    for reason, n in churn_events["reason_code"].value_counts().items():
        print(f"    {reason:<15} {n:>4} ({n/len(churn_events)*100:.1f}%)")

    _line()


# ── main ──────────────────────────────────────────────────────────────────────

def main():
    print()
    _line("RavenStack — data profile")
    print()
    acc, sub, fu, st, ce = load_all()

    profile("accounts",        acc)
    profile("subscriptions",   sub)
    profile("feature_usage",   fu)
    profile("support_tickets", st)
    profile("churn_events",    ce)

    summarise(acc, sub, fu, st, ce)
    ok = validate(acc, sub, fu, st, ce)

    print()
    print("  ✓ all good — safe to run script 02" if ok else "  ✗ fix issues above before continuing")
    print()
    return acc, sub, fu, st, ce


if __name__ == "__main__":
    main()
