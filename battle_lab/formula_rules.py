"""Directional combat formula and widget inclusion evidence.
Community arithmetic, not publisher engine. Official FAQ confirms
simultaneous attacks, general hero skills on either side and stat source.
https://kingshotsim.com/damage-formula
https://kingshotsim.com/skillmod
https://centurygames.helpshift.com/hc/en/140-kingshot/faq/9125-combat-faq-1783436100/
"""
import math
from collections import defaultdict

def skill_families(attacker,defender):
    def product(e,codes):return math.prod(1+e.get(c,0)/100 for c in codes)
    return {"damage_up":product(attacker,(101,102,103)),
            "opponent_defense_down":product(attacker,(211,212)),
            "opponent_damage_down":product(defender,(201,202,203)),
            "defense_up":product(defender,(111,112,113))}

def multiplier(attacker,defender):
    f=skill_families(attacker,defender)
    return f["damage_up"]*f["opponent_defense_down"]/(f["opponent_damage_down"]*f["defense_up"])

def damage(count,army_min,attack,defense,type_bonus,skillmod,*,weight=1.,incoming=1.,terror=1.,fatigue=1.):
    return math.sqrt(count*army_min)*attack/defense*type_bonus*skillmod*weight*incoming*terror*fatigue/100

def widget_reconciliation(leaders,role,panel,column):
    """The passive widget stats and exclusive role skill are different.
    For a report with role bonuses explicitly included, suppress a role skill
    only where its aggregate matches that exact role/stat row. A missing or
    mismatched row is unresolved, not proof of hidden inclusion/exclusion.
    """
    from .hero_model import CATALOG
    if role not in ("attacker","defender") or column not in ("left","right"):raise ValueError("Unknown widget owner role")
    stat_by_op={101:"lethality",102:"attack",112:"defense",113:"health"}
    expected=defaultdict(float); pending=[]
    out=[]
    for x in leaders:
        n=x.get("widget")
        if type(n) is not int or not 0<=n<=5:raise ValueError("Missing widget skill level")
        w=CATALOG[x["name"]].get("widget")
        if not n:out.append(dict(x));continue
        if not w:raise ValueError("Widget on unsupported hero")
        if w.get("mode")!=role:
            out.append({**x,"widget":0})
            continue
        if w.get("unmodeled") or any(e["op"] not in stat_by_op or e.get("scope") or e.get("chance",100)!=100 for e in w["effects"]):
            raise ValueError("Unresolved widget effect: "+x["name"])
        for e in w["effects"]:expected[stat_by_op[e["op"]]]+=e["values"][n-1]
        pending.append(w["name"])
        out.append({**x,"widget":0})
    if expected:
        if not panel or not panel.get("included_in_stat_bonuses") or panel.get("conflicts") or panel.get("unread"):
            raise ValueError("Role widget inclusion unresolved")
        prefix="rally" if role=="attacker" else "defender"
        rows={r["key"]:r for r in panel["rows"]}
        for stat,value in expected.items():
            r=rows.get(prefix+"_"+stat)
            if not r or not math.isclose(r[column],value,abs_tol=.05):
                raise ValueError(f"Widget inclusion unresolved for {role} {stat}: expected {value:g}% matching explicit role row")
    return out,{"role":role,"status":"role_rows_match_expected_widget_totals" if expected else "no_eligible_role_widgets","expected":dict(expected),"skills":pending,"note":"Matching rows support inclusion; do not double count. Not independent source attribution."}

def coverage():
    from .hero_model import CATALOG
    from .adviser import ALL_JOINER_DATA
    from .troop_progression import ROWS
    skills=[(h["name"],s) for h in CATALOG.values() for s in h["skills"]]
    widgets=[(h["name"],h["widget"]) for h in CATALOG.values() if h.get("widget")]
    return {"heroes":len(CATALOG),"expedition_catalog":len(skills),
            "expedition_mapped":sum(not s.get("unmodeled") for _,s in skills),
            "unmodeled_expediton":[{"hero":n,"skill":s["name"],"reason":s["unmodeled"]} for n,s in skills if s.get("unmodeled")],
            "widget_catalog":len(widgets),"unmodeled_widgets":[n for n,w in widgets if w.get("unmodeled")],
            "joiner_catalog":len(ALL_JOINER_DATA),"joiner_mapped":sum(s.get("status")!="unmodeled" for s in ALL_JOINER_DATA),
            "troop_rows":len(ROWS),"troop_hidden_coefficients":sum(r["combat_base"] is not None for r in ROWS.values()),
            "limitations":["Actual participant tier/TG distribution incomplete","Event-specific Masters activation and stacking unverified","Mixed-tier depletion and skill proc scope unverified","Fatigue is a community hypothesis","Full server formula unavailable"]}
