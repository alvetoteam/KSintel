"""Automatic report-local inference; no global rules learned from one outcome."""
MATCH_PCT=.9
MIN_GAIN_PP=.1

def select(baseline,candidates,enabled=True):
    # Match both armies, not a percentage copied from the hero description.
    # Use the same seed ensemble; never pick a lucky individual seed.
    def qualifies(r):
        return (r.get("action",{}).get("kind")=="enable_skill"
                and not r["unresolved"] and r["winner_agreement"]==1.
                and r["mean_bias_pct"]<=MATCH_PCT
                and baseline["error"]-r["error"]>=MIN_GAIN_PP
                and r["mean_bias_pct"]<=baseline["mean_bias_pct"]
                and all(a<=b+.01 for a,b in zip(r["side_errors"],baseline["side_errors"])))
    eligible=sorted((r for r in candidates if qualifies(r)),key=lambda r:(r["error"],r["mean_bias_pct"],r["label"]))
    chosen=eligible[0] if enabled and eligible else baseline
    adopted=chosen is not baseline
    return {"enabled":enabled,"adopted":adopted,"status":"inferred_active_for_this_report" if adopted else "baseline_retained",
            "selected":dict(chosen),"match_pct":MATCH_PCT,"min_gain_pp":MIN_GAIN_PP,
            "reason":"Skill-enabled replay met the matching criteria" if adopted else "Auto selection disabled" if not enabled else "No eligible skill improved both-army fit enough",
            "confirmed":False,"scope":"report_only","note":"Selected model is an inferred fit, not proof of actual activation or a new global probability."}

def meets_target(row):
    return (row["error"]<=MATCH_PCT and max(row["side_errors"])<=MATCH_PCT
            and row["mean_bias_pct"]<=MATCH_PCT and not row["unresolved"]
            and row["winner_agreement"]==1.)
