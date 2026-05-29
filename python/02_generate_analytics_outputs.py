"""
Script 2 — generate the six processed CSVs used by Excel and Power BI.

Two quirks fixed here that aren't obvious from the schema:

1. Plan-change rows: when an account upgrades/downgrades, a new sub row is
   created but the OLD one keeps its null end_date. So most accounts have
   7-10 'active' subs simultaneously — summing them inflates MRR ~8x.
   Fix: take the LATEST (max start_date) sub per account per month.

2. Churned accounts still have open subs: the synthetic data only sets
   end_date for churn events, not for the lingering history rows. So
   churned accounts never disappear from a naive snapshot and churn_mrr
   always comes out zero.
   Fix: use churn_events to exclude accounts from months after their churn.
"""

import os
import pandas as pd
import numpy as np

RAW       = "data/raw"
PROCESSED = "data/processed"
os.makedirs(PROCESSED, exist_ok=True)


# ── shared loader ─────────────────────────────────────────────────────────────

def _bools(s):
    return s.astype(str).str.strip().str.lower() == "true"


def load_data():
    acc = pd.read_csv(f"{RAW}/ravenstack_accounts.csv", parse_dates=["signup_date"])
    acc["is_trial"]   = _bools(acc["is_trial"])
    acc["churn_flag"] = _bools(acc["churn_flag"])

    sub = pd.read_csv(f"{RAW}/ravenstack_subscriptions.csv",
                      parse_dates=["start_date","end_date"])
    for col in ["is_trial","upgrade_flag","downgrade_flag","churn_flag","auto_renew_flag"]:
        sub[col] = _bools(sub[col])
    sub["mrr_amount"] = pd.to_numeric(sub["mrr_amount"], errors="coerce").fillna(0)
    sub["arr_amount"] = pd.to_numeric(sub["arr_amount"], errors="coerce").fillna(0)

    fu = pd.read_csv(f"{RAW}/ravenstack_feature_usage.csv", parse_dates=["usage_date"])
    fu["is_beta_feature"] = _bools(fu["is_beta_feature"])
    fu["error_count"]     = pd.to_numeric(fu["error_count"], errors="coerce").fillna(0).astype(int)

    st = pd.read_csv(f"{RAW}/ravenstack_support_tickets.csv",
                     parse_dates=["submitted_at","closed_at"])
    st["escalation_flag"]    = _bools(st["escalation_flag"])
    st["satisfaction_score"] = pd.to_numeric(st["satisfaction_score"], errors="coerce")

    ce = pd.read_csv(f"{RAW}/ravenstack_churn_events.csv", parse_dates=["churn_date"])
    for col in ["preceding_upgrade_flag","preceding_downgrade_flag","is_reactivation"]:
        ce[col] = _bools(ce[col])
    ce["refund_amount_usd"] = pd.to_numeric(ce["refund_amount_usd"], errors="coerce").fillna(0)

    return acc, sub, fu, st, ce


# ── 1. MRR waterfall ──────────────────────────────────────────────────────────

def _snapshot(paid, m_start, m_end):
    """
    One MRR value per account for a given month.
    paid must already have 'end_filled' and 'acct_churn_date' columns.
    """
    active = paid[
        (paid["start_date"] <= m_end) &
        (paid["end_filled"]  > m_start) &
        # exclude accounts that churned before this month started
        (paid["acct_churn_date"].isna() | (paid["acct_churn_date"] >= m_start))
    ]
    # take the latest sub per account (handles the multiple-open-subs quirk)
    return active.sort_values("start_date").groupby("account_id")["mrr_amount"].last()


def build_mrr_waterfall(sub, ce):
    paid = sub[~sub["is_trial"] & (sub["mrr_amount"] > 0)].copy()
    ref_date = paid["start_date"].max()
    paid["end_filled"] = paid["end_date"].fillna(pd.Timestamp("2099-12-31"))

    # latest churn date per account — used to kick them out of future snapshots
    churn_dates = (
        ce.groupby("account_id")["churn_date"].max()
        .reset_index().rename(columns={"churn_date": "acct_churn_date"})
    )
    paid = paid.merge(churn_dates, on="account_id", how="left")

    months = pd.period_range(paid["start_date"].min().to_period("M"),
                             ref_date.to_period("M"), freq="M")

    snaps = {}
    for m in months:
        snaps[m] = _snapshot(paid, m.start_time.normalize(), m.end_time.normalize())

    records = []
    for i, m in enumerate(months):
        curr = snaps[m]
        prev = snaps[months[i - 1]] if i > 0 else pd.Series(dtype=float)

        delta = curr.subtract(prev, fill_value=0)

        new_mrr   = curr[(prev.reindex(curr.index).fillna(0)  == 0) & (curr > 0)].sum()
        churn_mrr = prev[(curr.reindex(prev.index).fillna(0) == 0) & (prev > 0)].sum()
        exp_mrr   = delta[(delta > 0) & (prev.reindex(delta.index).fillna(0) > 0)].sum()
        con_mrr   = delta[(delta < 0) & (curr.reindex(delta.index).fillna(0) > 0)].abs().sum()

        starting   = float(prev.sum())
        ending     = float(curr.sum())
        recon_diff = round(ending - (starting + new_mrr + exp_mrr - con_mrr - churn_mrr), 2)
        nrr = (starting + exp_mrr - con_mrr - churn_mrr) / starting * 100 if starting else 0
        grr = min(100, (starting - con_mrr - churn_mrr) / starting * 100) if starting else 0

        records.append({
            "month":               str(m),
            "starting_mrr":        round(starting,            2),
            "new_mrr":             round(new_mrr,             2),
            "expansion_mrr":       round(exp_mrr,             2),
            "contraction_mrr":     round(con_mrr,             2),
            "churn_mrr":           round(churn_mrr,           2),
            "ending_mrr":          round(ending,              2),
            "net_new_mrr":         round(ending - starting,   2),
            "reconciliation_diff": recon_diff,
            "nrr_pct":             round(nrr, 2),
            "grr_pct":             round(grr, 2),
        })

    df = pd.DataFrame(records)
    df.to_csv(f"{PROCESSED}/mrr_waterfall.csv", index=False)
    print(f"  [1/5] mrr_waterfall.csv          — {len(df)} rows")

    bad = df[df["reconciliation_diff"].abs() > 1]
    if not bad.empty:
        print(f"  WARNING: {len(bad)} months with recon diff > $1 — check the CSV")

    return df


# ── 2. churn summary ──────────────────────────────────────────────────────────

def build_churn_summary(ce, sub, acc):
    # last paid sub per churned account — gives us the MRR they walked away from
    last_sub = (
        sub[sub["churn_flag"] & ~sub["is_trial"] & (sub["mrr_amount"] > 0)]
        .sort_values("start_date")
        .groupby("account_id", as_index=False)
        .last()[["account_id","mrr_amount","arr_amount","plan_tier"]]
        .rename(columns={"mrr_amount":"churned_mrr",
                         "arr_amount":"churned_arr",
                         "plan_tier": "sub_plan_tier"})
    )

    df = ce.merge(
        acc[["account_id","account_name","industry","country","referral_source"]],
        on="account_id", how="left"
    ).merge(last_sub, on="account_id", how="left")

    df["churn_month"]  = df["churn_date"].dt.to_period("M").astype(str)
    df["churned_mrr"]  = df["churned_mrr"].fillna(0)
    df["churned_arr"]  = df["churned_arr"].fillna(0)

    cols = [
        "churn_event_id","account_id","account_name",
        "churn_date","churn_month","reason_code",
        "churned_mrr","churned_arr","refund_amount_usd","is_reactivation",
        "preceding_upgrade_flag","preceding_downgrade_flag",
        "industry","sub_plan_tier","country","referral_source","feedback_text",
    ]
    out = df[cols].sort_values("churn_date")
    out.to_csv(f"{PROCESSED}/churn_summary.csv", index=False)
    print(f"  [2/5] churn_summary.csv          — {len(out)} rows")
    return out


# ── 3. cohort retention ───────────────────────────────────────────────────────

def build_cohort_retention(sub):
    paid = sub[~sub["is_trial"] & (sub["mrr_amount"] > 0)].copy()
    ref_date = paid["start_date"].max()
    paid["end_filled"] = paid["end_date"].fillna(pd.Timestamp("2099-12-31"))

    # cohort = month of first paid sub for each account
    first = (
        paid.groupby("account_id")["start_date"].min()
        .reset_index().rename(columns={"start_date":"cohort_date"})
    )
    first["cohort_month"] = first["cohort_date"].dt.to_period("M")

    months = pd.period_range(paid["start_date"].min().to_period("M"),
                             ref_date.to_period("M"), freq="M")

    # build active-account set per month
    records = []
    for m in months:
        m_s = m.start_time.normalize()
        m_e = m.end_time.normalize()
        active_ids = paid[
            (paid["start_date"] <= m_e) &
            (paid["end_filled"]  > m_s)
        ]["account_id"].unique()
        for aid in active_ids:
            records.append({"account_id": aid, "active_month": m})

    active_df = pd.DataFrame(records)
    active_df = active_df.merge(first[["account_id","cohort_month"]], on="account_id")
    active_df["period_number"] = (
        active_df["active_month"].apply(lambda x: x.ordinal) -
        active_df["cohort_month"].apply(lambda x: x.ordinal)
    )
    active_df = active_df[active_df["period_number"] >= 0]

    cohort_sizes = first.groupby("cohort_month").size().reset_index(name="cohort_size")
    ret = (
        active_df.groupby(["cohort_month","period_number"])["account_id"]
        .nunique().reset_index(name="retained_accounts")
    )
    ret = ret.merge(cohort_sizes, on="cohort_month")
    ret["retention_rate_pct"] = (ret["retained_accounts"] / ret["cohort_size"] * 100).round(2)
    ret["cohort_month"]       = ret["cohort_month"].astype(str)

    out = ret[["cohort_month","cohort_size","period_number","retained_accounts","retention_rate_pct"]]
    out = out.sort_values(["cohort_month","period_number"])
    out.to_csv(f"{PROCESSED}/cohort_retention.csv", index=False)
    print(f"  [3/5] cohort_retention.csv       — {len(out)} rows")
    return out


# ── 4. customer health scores ─────────────────────────────────────────────────

def build_health_scores(acc, sub, fu, st):
    ref_date = sub["start_date"].max()

    sub_map = sub[["subscription_id","account_id"]].drop_duplicates()
    fu2 = fu.merge(sub_map, on="subscription_id", how="inner")

    usage = fu2.groupby("account_id").agg(
        total_events       = ("usage_id",           "count"),
        unique_features    = ("feature_name",        "nunique"),
        last_usage_date    = ("usage_date",           "max"),
        beta_events        = ("is_beta_feature",      "sum"),
        recent_90d_events  = ("usage_date",
                              lambda x: (x >= ref_date - pd.Timedelta(days=90)).sum()),
    ).reset_index()
    usage["days_since_usage"] = (ref_date - usage["last_usage_date"]).dt.days

    support = st.groupby("account_id").agg(
        ticket_count     = ("ticket_id",              "count"),
        avg_csat         = ("satisfaction_score",     "mean"),
        escalation_count = ("escalation_flag",        "sum"),
    ).reset_index()

    # current MRR = latest ACTIVE (null end_date) sub per account
    active_sub = sub[~sub["is_trial"] & (sub["mrr_amount"] > 0) & sub["end_date"].isna()]
    contract = (
        active_sub.sort_values("start_date")
        .groupby("account_id")
        .agg(
            current_mrr    = ("mrr_amount",    "last"),
            has_auto_renew = ("auto_renew_flag","any"),
        ).reset_index()
    )
    # upgrade/downgrade history from all time (not just active sub)
    all_paid = sub[~sub["is_trial"] & (sub["mrr_amount"] > 0)]
    history = all_paid.groupby("account_id").agg(
        has_upgraded   = ("upgrade_flag",  "any"),
        has_downgraded = ("downgrade_flag","any"),
    ).reset_index()

    active_accts = acc[~acc["churn_flag"]][["account_id","account_name","plan_tier","industry","country"]]

    df = (
        active_accts
        .merge(usage,    on="account_id", how="left")
        .merge(support,  on="account_id", how="left")
        .merge(contract, on="account_id", how="left")
        .merge(history,  on="account_id", how="left")
    )

    # fill missing so scores don't blow up
    df["total_events"]     = df["total_events"].fillna(0)
    df["unique_features"]  = df["unique_features"].fillna(0)
    df["days_since_usage"] = df["days_since_usage"].fillna(999)
    df["beta_events"]      = df["beta_events"].fillna(0)
    df["recent_90d_events"]= df["recent_90d_events"].fillna(0)
    df["ticket_count"]     = df["ticket_count"].fillna(0)
    df["avg_csat"]         = df["avg_csat"].fillna(3.0)
    df["escalation_count"] = df["escalation_count"].fillna(0)
    df["current_mrr"]      = df["current_mrr"].fillna(0)
    df["has_auto_renew"]   = df["has_auto_renew"].fillna(False)
    df["has_upgraded"]     = df["has_upgraded"].fillna(False)
    df["has_downgraded"]   = df["has_downgraded"].fillna(False)

    # usage score 0–40
    # raised thresholds so typical accounts no longer max out every sub-component
    recency = np.where(df["days_since_usage"] <=  7, 10,   # tighter than before (was 14/30/60)
              np.where(df["days_since_usage"] <= 14,  7,
              np.where(df["days_since_usage"] <= 30,  3, 0)))
    usage_s = (
        np.clip(df["total_events"]    / 100, 0, 1) * 15 +  # was /50
        np.clip(df["unique_features"] /  15, 0, 1) * 10 +  # was /10
        recency +
        np.clip(df["beta_events"]     /   8, 0, 1) *  5    # was /3
    ).clip(0, 40).round(1)

    # support score 0–25
    # removed CSAT bonus (was inflating scores and double-counting with engagement)
    # steeper ticket penalty so even low ticket counts reduce the score meaningfully
    support_s = (
        25
        - np.clip(df["ticket_count"]    / 3, 0, 8) * 3     # was /5
        - np.clip(df["escalation_count"],   0, 2) * 5      # was *4
    ).clip(0, 25).round(1)

    # contract score 0–20
    # auto_renew reduced from +8 to +5 — 80% of accounts have it, too easy to collect
    contract_s = (
        np.where(df["has_auto_renew"],  5, 0) +
        np.where(df["has_upgraded"],    7, 0) +
        np.where(df["has_downgraded"], -4, 0) +
        np.clip(df["current_mrr"] / 1000, 0, 1) * 5
    ).clip(0, 20).round(1)

    # engagement score 0–15
    # CSAT now carries more weight here (10 pts) since it was removed from support
    engage_s = (
        np.clip(df["beta_events"] /  8, 0, 1) *  5 +   # was /3 * 8
        (df["avg_csat"] - 1) / 4             * 10      # was *7
    ).clip(0, 15).round(1)

    df["usage_score"]      = usage_s
    df["support_score"]    = support_s
    df["contract_score"]   = contract_s
    df["engagement_score"] = engage_s
    df["health_score"]     = (usage_s + support_s + contract_s + engage_s).clip(0, 100).round(1)

    # bins recalibrated after reweighting (scores now span ~43–91, mean ~68)
    df["health_tier"] = pd.cut(
        df["health_score"],
        bins=[-0.1, 49.9, 64.9, 74.9, 100.1],
        labels=["Critical","At-Risk","Neutral","Healthy"],
    )

    cols = [
        "account_id","account_name","plan_tier","industry","country",
        "current_mrr","health_score","health_tier",
        "usage_score","support_score","contract_score","engagement_score",
        "total_events","unique_features","days_since_usage","recent_90d_events",
        "ticket_count","avg_csat","escalation_count",
        "has_auto_renew","has_upgraded","has_downgraded",
    ]
    out = df[cols].sort_values("health_score", ascending=False)
    out.to_csv(f"{PROCESSED}/customer_health_scores.csv", index=False)
    print(f"  [4/5] customer_health_scores.csv — {len(out)} rows")
    return out


# ── 5. executive KPIs ─────────────────────────────────────────────────────────

def build_executive_kpis(waterfall, ce, health, acc, sub):
    last  = waterfall.iloc[-1]
    tiers = health["health_tier"].value_counts().to_dict()

    kpis = [
        # revenue
        ("Ending MRR",               f"${last['ending_mrr']:,.0f}",   last["month"],    "Revenue"),
        ("Starting MRR",             f"${last['starting_mrr']:,.0f}", last["month"],    "Revenue"),
        ("New MRR",                  f"${last['new_mrr']:,.0f}",       last["month"],    "Revenue"),
        ("Expansion MRR",            f"${last['expansion_mrr']:,.0f}",last["month"],    "Revenue"),
        ("Contraction MRR",          f"${last['contraction_mrr']:,.0f}",last["month"],  "Revenue"),
        ("Churn MRR",                f"${last['churn_mrr']:,.0f}",    last["month"],    "Revenue"),
        ("Net New MRR",              f"${last['net_new_mrr']:,.0f}",  last["month"],    "Revenue"),
        # retention
        ("Net Revenue Retention",    f"{last['nrr_pct']:.1f}%",       last["month"],    "Retention"),
        ("Gross Revenue Retention",  f"{last['grr_pct']:.1f}%",       last["month"],    "Retention"),
        ("Avg NRR (all months)",     f"{waterfall['nrr_pct'].mean():.1f}%", "All Time", "Retention"),
        # customers
        ("Active Accounts",          f"{acc[~acc['churn_flag']].shape[0]:,}", "Current", "Customers"),
        ("Account Churn Rate",       f"{acc['churn_flag'].mean()*100:.1f}%",  "All Time","Customers"),
        ("Total Churn Events",       f"{len(ce):,}",                   "All Time",       "Customers"),
        # health
        ("Healthy Customers",        f"{tiers.get('Healthy',  0):,}", "Current",        "Health"),
        ("Neutral Customers",        f"{tiers.get('Neutral',  0):,}", "Current",        "Health"),
        ("At-Risk Customers",        f"{tiers.get('At-Risk',  0):,}", "Current",        "Health"),
        ("Critical Customers",       f"{tiers.get('Critical', 0):,}", "Current",        "Health"),
    ]

    df = pd.DataFrame(kpis, columns=["metric","value","period","category"])
    df.to_csv(f"{PROCESSED}/executive_kpis.csv", index=False)
    print(f"  [5/5] executive_kpis.csv         — {len(df)} rows")
    return df


# ── main ──────────────────────────────────────────────────────────────────────

def main():
    print()
    print("=" * 60)
    print("  RavenStack — generating processed outputs")
    print("=" * 60)
    print()

    acc, sub, fu, st, ce = load_data()

    waterfall = build_mrr_waterfall(sub, ce)
    churn     = build_churn_summary(ce, sub, acc)
    cohort    = build_cohort_retention(sub)
    health    = build_health_scores(acc, sub, fu, st)
    kpis      = build_executive_kpis(waterfall, ce, health, acc, sub)

    print()
    print("  latest month waterfall:")
    last = waterfall.iloc[-1]
    for col in ["starting_mrr","new_mrr","expansion_mrr","contraction_mrr",
                "churn_mrr","ending_mrr","reconciliation_diff","nrr_pct"]:
        print(f"    {col:<25} {last[col]}")

    print()
    print("  health tier breakdown:")
    for tier, n in health["health_tier"].value_counts().items():
        print(f"    {str(tier):<12} {n} accounts")
    print()


if __name__ == "__main__":
    main()
