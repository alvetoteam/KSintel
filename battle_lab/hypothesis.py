"""Bounded post-battle hypothesis audit. No automatic calibration or rules changes.
Observed results are only passed to the scorer, never to simulate().
Predetermined scenarios and seeds; no selection of a lucky RNG seed.
"""
from statistics import mean
from .adviser import simulate

SEEDS=tuple(range(24))
THRESHOLD=5.0
TERROR_GRID=(.1,.25,.5)
SIDES=("attacker","defender")

def observed_actual(pages,vision,chosen,totals):
    from .ai_vision import merge
    from .layout import reconcile
    first=next((p for p in pages if p.get("page_index")==1 and p.get("is_overview")),None)
    if first is None:raise ValueError("Verified overview required")
    outcome=first.get("outcomes",{})
    keys=("Losses","Injured","Lightly Injured","Residents")
    rows=[outcome.get(k) for k in keys]
    if any(not isinstance(r,(tuple,list)) or len(r)!=2 or any(type(n) is not int or n<0 for n in r) for r in rows):
        raise ValueError("Complete observed outcome required")
    raw,_=reconcile(pages)
    if not raw or any(sum(r[i] for r in rows)!=raw[i] for i in (0,1)):
        raise ValueError("Observed troop totals do not reconcile")
    roles=[merge(vision,s,chosen).get("role") for s in ("left","right")]
    if set(roles)!=set(SIDES):raise ValueError("Battle roles unverified")
    indexes=[roles.index(s) for s in SIDES]
    if tuple(raw[i] for i in indexes)!=tuple(totals):raise ValueError("Profile total mismatch")
    return tuple(rows[-1][i] for i in indexes)

def audit(profiles,actual):
    if len(profiles)!=2 or len(actual)!=2:raise ValueError("Two sides required")
    totals=tuple(sum(p["counts"]) for p in profiles)
    if any(type(x) is not int or not 0<=x<=n for x,n in zip(actual,totals)):raise ValueError("Invalid actual totals")
    removed=tuple(n-a for n,a in zip(totals,actual))
    # Use observed removals for each side; if zero, normalize by initial troops.
    denom=tuple(r or n for r,n in zip(removed,totals))
    def score(label,p,terror=None):
        runs=[simulate(*p,seed=s,terror_hypothesis=terror) for s in SEEDS]
        errors=[[100*abs(r["remaining"][i]-actual[i])/denom[i] for i in (0,1)] for r in runs]
        return {"label":label,"status":"hypothesis_only",
                "mean_residents":[round(mean(r["remaining"][i] for r in runs)) for i in (0,1)],
                "resident_ranges":[[min(r["remaining"][i] for r in runs),max(r["remaining"][i] for r in runs)] for i in (0,1)],
                "side_errors":[round(mean(e[i] for e in errors),2) for i in (0,1)],
                "error":round(mean(max(e) for e in errors),2),
                "unresolved":sum(r["winner"]=="unresolved" for r in runs)}
    base=score("Baseline: resolved troop strength / modeled skills",profiles)
    from .troop_strength import strength_ledger
    strength=[strength_ledger(p) for p in profiles]
    result={"actual":list(actual),"totals":list(totals),"baseline":base,"threshold_pct":THRESHOLD,
            "seeds":list(SEEDS),"troop_strength":strength,"candidates":[],"confirmed":False,
            "metric":"Mean worst-side absolute removed-troop error across fixed seeds; zero removals use initial troops.",
            "note":"Improvement supports investigation only, not proof of activation. No automatic promotion."}
    if base["error"]<=THRESHOLD:return result
    candidates=[]
    # Re-test uncertain round skill mappings one at a time, not fixed passive bonuses.
    # Bound to six skills plus the three pre-declared Terror variants per eligible side.
    for side,p in enumerate(profiles):
        keys=sorted({r[-1] for r in p["compiled"] if len(r)>4 and (r[4]<100 or r[6]>1)})
        for key in keys:
            if len(candidates)>=6:break
            q=list(profiles);q[side]={**p,"compiled":tuple(r for r in p["compiled"] if len(r)==4 or r[-1]!=key)}
            candidates.append(score(SIDES[side]+": omit "+key,q))
    for side,p in enumerate(profiles):
        if p.get("terror_levels") and p["terror_levels"][0]:
            for prob in TERROR_GRID:
                candidates.append(score(SIDES[side]+": Sophia Terror; assumed "+str(int(prob*100))+"% per 2 turns; front-class mark, multiplicative stacking",profiles,(side,prob)))
    for row in candidates:
        row["improvement_pp"]=round(base["error"]-row["error"],2)
    result["candidates"]=sorted(candidates,key=lambda r:(r["error"],r["label"]))
    from .mechanics_audit import audit as mechanics_audit
    result["mechanics_audit"]=mechanics_audit(profiles,actual)
    from .tg_audit import audit as tg_audit
    try:result["tg_audit"]=tg_audit(profiles,actual)
    except ValueError as exc:result["tg_blocked"]=str(exc)
    return result

def from_report(vision,pages,chosen):
    from .ai_vision import automatic_profile
    from .adviser import observed_stats,profile
    rows,data=automatic_profile(vision,pages,chosen)
    stats=observed_stats(rows)
    p=[profile(data[s],stats[i],s) for i,s in enumerate(SIDES)]
    actual=observed_actual(pages,vision,chosen,[sum(x["counts"]) for x in p])
    result=audit(p,actual)
    from .ai_vision import merge
    from .equipment_audit import audit as equipment_audit
    result["equipment_reconciliation"]={}
    for side in ("left","right"):
        s=merge(vision,side,chosen)
        role=s.get("role")
        try:result["equipment_reconciliation"][role]=equipment_audit(s.get("equipment",[]),s.get("hero_comparison",[]),stats[SIDES.index(role)])
        except (ValueError,TypeError,KeyError) as exc:result["equipment_reconciliation"][role]={"blocked":str(exc)}
    return result

def format_hypotheses(r):
    if "blocked" in r:return "**Hypothesis audit blocked:** "+r["blocked"]
    b=r["baseline"]
    lines=["**Hypothesis audit | diagnostic only**",
           "Actual residents: "+"/".join(f"{v:,}" for v in r["actual"]),
           f"Baseline worst-side error: {b['error']:.2f}% across {len(r['seeds'])} fixed seeds.",
           "Baseline mean residents: "+"/".join(f"{v:,}" for v in b["mean_residents"])]
    from .troop_strength import format_strength
    if r.get("troop_strength"):lines.insert(1,format_strength(r["troop_strength"]))
    if r.get("equipment_reconciliation"):
        from .equipment_audit import format_audit as format_equipment
        for role,eq in r["equipment_reconciliation"].items():
            lines.append(role.title()+" equipment: "+(eq["blocked"] if "blocked" in eq else format_equipment(eq)))
    for x in r["candidates"][:5]:
        lines.append(f"{x['label']}: error {x['error']:.2f}% | improvement {x['improvement_pp']:+.2f} pp | mean residents "+"/".join(f"{v:,}" for v in x["mean_residents"]))
    if not r["candidates"]:lines.append("No extra hypothesis tested: threshold not exceeded or no eligible modeled skill.")
    if r.get("tg_audit"):
        from .tg_audit import format_audit as format_tg
        lines.append(format_tg(r["tg_audit"]))
    if r.get("mechanics_audit"):
        from .mechanics_audit import format_audit
        lines.append(format_audit(r["mechanics_audit"]))
    lines.append("Hypotheses are not confirmed activations. Validate on independent reports; never fit hidden probabilities or add event bonuses without evidence.")
    return "\n".join(lines)

if __name__=="__main__":
    import json
    from .reference_lineup import reference_profiles
    from .validation import ACTUAL_REMAINING
    print(json.dumps(audit(reference_profiles(),ACTUAL_REMAINING),indent=2))
