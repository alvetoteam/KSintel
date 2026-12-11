"""Bounded post-battle hypothesis audit with automatic report-local selection.
Observed results are only passed to the scorer, never to simulate().
Predetermined scenarios and seeds; no selection of a lucky RNG seed.
"""
from statistics import mean
from .adviser import simulate

SEEDS=tuple(range(24))
THRESHOLD=0.9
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

def audit(profiles,actual,*,auto_adopt=True):
    from .skill_selection import select,meets_target
    if len(profiles)!=2 or len(actual)!=2:raise ValueError("Two sides required")
    totals=tuple(sum(p["counts"]) for p in profiles)
    if any(type(x) is not int or not 0<=x<=n for x,n in zip(actual,totals)):raise ValueError("Invalid actual totals")
    removed=tuple(n-a for n,a in zip(totals,actual))
    # Use observed removals for each side; if zero, normalize by initial troops.
    denom=tuple(r or n for r,n in zip(removed,totals))
    expected_winner="attacker" if actual[0] and not actual[1] else "defender" if actual[1] and not actual[0] else "draw" if not any(actual) else None
    def score(label,p,terror=None,action=None,mechanics=None):
        runs=[simulate(*p,seed=s,terror_hypothesis=terror,mechanics=mechanics) for s in SEEDS]
        errors=[[100*abs(r["remaining"][i]-actual[i])/denom[i] for i in (0,1)] for r in runs]
        means=[round(mean(r["remaining"][i] for r in runs)) for i in (0,1)]
        return {"label":label,"status":"hypothesis_only","action":action or {"kind":"baseline"},
                "mean_bias_pct":round(max(100*abs(v-a)/d for v,a,d in zip(means,actual,denom)),2),
                "winner_agreement":sum(expected_winner is None or r["winner"]==expected_winner for r in runs)/len(runs),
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
            "note":"A qualifying enabled skill can be automatically selected for this report, not globally confirmed.",
            "selection":select(base,[],auto_adopt),"acceptance":{"target_pct":THRESHOLD,"baseline_pass":meets_target(base),"selected_fit_pass":meets_target(base),"validated_prediction":False}}
    if base["error"]<=THRESHOLD:return result
    candidates=[]
    # Re-test uncertain round skill mappings one at a time, not fixed passive bonuses.
    # Bound to six skills plus the three pre-declared Terror variants per eligible side.
    for side,p in enumerate(profiles):
        keys=sorted({r[-1] for r in p["compiled"] if len(r)>4 and (r[4]<100 or r[6]>1)})
        for key in keys:
            if len(candidates)>=6:break
            q=list(profiles);q[side]={**p,"compiled":tuple(r for r in p["compiled"] if len(r)==4 or r[-1]!=key)}
            candidates.append(score(SIDES[side]+": omit "+key,q,action={"kind":"omit_skill","side":side,"skill":key}))
    for side,p in enumerate(profiles):
        if p.get("terror_levels") and p["terror_levels"][0]:
            for prob in TERROR_GRID:
                candidates.append(score(SIDES[side]+": Sophia Terror; assumed "+str(int(prob*100))+"% per 2 turns; front-class mark, multiplicative stacking",profiles,(side,prob),action={"kind":"enable_skill","side":side,"skill":"Sophia:Terror","parameters":{"terror_hypothesis":[side,prob]}}))
    # Try one eligible missing duration skill at a time with both predeclared policies.
    for side,p in enumerate(profiles):
        for spec in p.get("duration_specs",[]):
            for policy in ("duration_refresh","duration_no_refresh"):
                q=[{**x,"duration_specs":[]} for x in profiles]
                q[side]["duration_specs"]=[spec]
                flags=("keyed_rolls","tg_base",policy)
                candidates.append(score(SIDES[side]+": enable "+spec[0]+" / "+policy,q,action={"kind":"enable_skill","side":side,"skill":spec[0],"parameters":{"duration_spec":list(spec),"mechanics":list(flags)}},mechanics=flags))
    for row in candidates:
        row["improvement_pp"]=round(base["error"]-row["error"],2)
    result["candidates"]=sorted(candidates,key=lambda r:(r["error"],r["label"]))
    result["selection"]=select(base,result["candidates"],auto_adopt)
    result["acceptance"]["selected_fit_pass"]=meets_target(result["selection"]["selected"])
    from .mechanics_audit import audit as mechanics_audit
    result["mechanics_audit"]=mechanics_audit(profiles,actual)
    from .tg_audit import audit as tg_audit
    try:result["tg_audit"]=tg_audit(profiles,actual)
    except ValueError as exc:result["tg_blocked"]=str(exc)
    return result

def from_report(vision,pages,chosen,*,auto_adopt=True):
    from .ai_vision import automatic_profile
    from .adviser import observed_stats,profile
    rows,data=automatic_profile(vision,pages,chosen)
    stats=observed_stats(rows)
    p=[profile(data[s],stats[i],s) for i,s in enumerate(SIDES)]
    actual=observed_actual(pages,vision,chosen,[sum(x["counts"]) for x in p])
    result=audit(p,actual,auto_adopt=auto_adopt)
    from .battle_optimizer import optimize_report
    try:result["optimizer"]=optimize_report(p)
    except (ValueError,KeyError,TypeError) as exc:result["optimizer"]={"blocked":str(exc)}
    from .ai_vision import merge
    from .equipment_audit import audit as equipment_audit
    from .battle_effects import report_audit
    left_role=merge(vision,"left",chosen).get("role")
    result["battle_effects"]=report_audit(pages,left_role)
    from .war_research import alliance_reference
    try:result["alliance_tech"]=alliance_reference()
    except (ValueError,KeyError) as exc:result["alliance_tech"]={"blocked":str(exc)}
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
    acceptance=r.get("acceptance",{})
    lines.append("Acceptance target: <=0.9% per side; baseline "+("PASS" if acceptance.get("baseline_pass") else "NOT MET")+"; selected fit "+("PASS" if acceptance.get("selected_fit_pass") else "NOT MET")+". Post-report selection is not independent validation.")
    if r.get("optimizer"):
        from .battle_optimizer import format_optimizer
        opt=r["optimizer"]
        lines.append("Optimizer blocked: "+opt["blocked"] if "blocked" in opt else format_optimizer(opt))
    if r.get("alliance_tech"):
        a=r["alliance_tech"]
        lines.append("Alliance Tech: "+("reference unavailable: "+a["blocked"] if "blocked" in a else "MAX assumed for both sides; "+str(len(a["accepted"]))+" resolved combat nodes; already included in report bonuses."))
    if r.get("battle_effects"):
        lines.append("Battle effects: "+str(len(r["battle_effects"]["effects"]))+" directional observed rows; no double counting.")
    sel=r.get("selection")
    if sel:
        s=sel["selected"]
        lines.extend(["**Auto skill selection: "+("ADOPTED FOR THIS REPORT" if sel["adopted"] else "BASELINE RETAINED")+"**",s["label"],f"Selected error: {s['error']:.2f}% | mean residents "+"/".join(f"{v:,}" for v in s["mean_residents"]),sel["reason"],sel["note"]])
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
    lines.append("Selected skill activation is inferred for this report only. Keep the baseline and validate on independent reports before changing global mechanics.")
    return "\n".join(lines)

if __name__=="__main__":
    import json
    from .reference_lineup import reference_profiles
    from .validation import ACTUAL_REMAINING
    print(json.dumps(audit(reference_profiles(),ACTUAL_REMAINING),indent=2))
