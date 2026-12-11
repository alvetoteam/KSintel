"""Evidence-first replay audit. Observed outcome is NEVER a simulation input.
A matching winner is insufficient. No tuning to a single report.
No replay certificate is issued while the engine is an approximation.
"""
from decimal import Decimal
from .adviser import TYPES, STATS, BASE
from .reference_lineup import scenario
from .validation import TOTALS, ACTUAL_REMAINING, ACTUAL_INJURED, ACTUAL_LIGHT, verify_observed

LAYERS=("hero_base","hero_gear","widget_passive","governor_gear","charms",
        "research","masters_passive","pets_passive","alliance_tech","vip",
        "skins","island","outposts","other_passive")
# Conditional skills and special-bonus layers are NOT passive percentages.
REQUIRED=("all_participant_groups","hero_skill_mapping","active_joiner_order",
          "bonus_source","special_bonus_activation","master_skill_mapping",
          "tier_depletion_rules","round_skill_triggers","injury_allocation")

def zero_stats():
    return {t:{s:Decimal(0) for s in STATS} for t in TYPES}

def player_ledger(layers):
    """A missing contribution is unknown, never a confirmed zero.
    Each category must provide all 12 cells and a source. This is a passive
    ledger only; it does not automatically approve data or predict battle stats.
    """
    if not isinstance(layers,dict) or set(layers)-set(LAYERS):
        raise ValueError("Use only recognized passive sources")
    total=zero_stats(); missing=[]; accepted=[]
    for name in LAYERS:
        row=layers.get(name)
        if not isinstance(row,dict) or not isinstance(row.get("source"),str) or not row["source"].strip() or row.get("confirmed") is not True:
            missing.append(name);continue
        values=row.get("stats")
        if not isinstance(values,dict) or set(values)!=set(TYPES):
            raise ValueError("All troop classes required: "+name)
        parsed=zero_stats()
        for t in TYPES:
            if not isinstance(values[t],dict) or set(values[t])!=set(STATS):
                raise ValueError("All four stats required: "+name)
            for s in STATS:
                v=values[t][s]
                if type(v) not in (int,float,str):raise ValueError("Invalid value")
                try:d=Decimal(str(v))
                except Exception:raise ValueError("Invalid decimal") from None
                if not d.is_finite() or not 0<=d<=20000:raise ValueError("Invalid passive bonus")
                parsed[t][s]=d
        for t in TYPES:
            for s in STATS:total[t][s]+=parsed[t][s]
        accepted.append(name)
    return {"known_passive":total,"accepted":accepted,"missing":missing,"complete":not missing}

def reconcile_members(members,expected):
    """Initial troops only, by unique participant and exact tier/TG.
    Never substitute an average tier or the member's surviving troops."""
    if type(expected) is not int or expected<=0 or not isinstance(members,list):
        raise ValueError("Positive first-page total required")
    groups={}; ids=set(); missing=[]
    for m in members:
        mid=m.get("id")
        if not isinstance(mid,str) or not mid or mid in ids:raise ValueError("Unique participant IDs required")
        ids.add(mid)
        rows=m.get("groups")
        if not rows:missing.append(mid);continue
        subtotal=0
        for r in rows:
            key=(r.get("type"),r.get("tier"),r.get("truegold"))
            n=r.get("count")
            if key[:2] not in BASE or type(key[2]) is not int or not 0<=key[2]<=10 or type(n) is not int or n<=0:raise ValueError("Unsupported or unknown exact troop group")
            groups[key]=groups.get(key,0)+n;subtotal+=n
        if type(m.get("initial")) is not int or subtotal!=m["initial"]:raise ValueError("Participant count mismatch")
    total=sum(groups.values())
    if total>expected:raise ValueError("Army count exceeds first-page total")
    return {"accounted":total,"unaccounted":expected-total,"missing_members":missing,
            "groups":[{"type":t,"tier":v,"truegold":g,"count":n} for (t,v,g),n in sorted(groups.items())],
            "complete":total==expected and not missing}

def check_buffs(rows):
    allowed={"squad_attack","squad_defense","squad_health","squad_lethality","enemy_attack_down","enemy_defense_down"}
    out={}
    for row in rows:
        key=row.get("type");v=row.get("percent")
        if key not in allowed or key in out or type(v) is not int or not 0<=v<=20:raise ValueError("Use each temporary buff once, max 20% per type")
        out[key]=v
    return out

def compare(totals,predicted,actual):
    """Compare only after simulation. Outcomes must conserve troop counts.
    No made-up per-member injury allocation. Zero observed denominator -> N/A."""
    if len(totals)!=2 or len(predicted)!=2 or len(actual)!=2:raise ValueError("Two sides required")
    rows=[]
    for n,p,a in zip(totals,predicted,actual):
        if any(type(v) is not int for v in (n,p,a)) or not 0<=p<=n or not 0<=a<=n:raise ValueError("Invalid survivor count")
        diff=p-a;removed=n-a
        rows.append({"initial":n,"actual_residents":a,"predicted_residents":p,"difference":diff,
                     "removed_error_pct":round(100*abs(diff)/removed,4) if removed else None})
    return rows

def reference_audit():
    # Frozen existing reference case; not a new extraction of screenshots.
    # The scenario uses observed stat totals and hypothetical group composition.
    result=scenario(True,True)
    comparison=compare(TOTALS,result["residents"],ACTUAL_REMAINING)
    legacy=compare(TOTALS,scenario(True,True,legacy=True)["residents"],ACTUAL_REMAINING)
    return {"case":"RAC vs KOR (stored reference)","comparison":comparison,"legacy_comparison":legacy,
            "observed_outcomes":{"injured":ACTUAL_INJURED,"lightly_injured":ACTUAL_LIGHT},
            "visible_participant_checks":verify_observed(),"missing":list(REQUIRED),
            "passive_layers_unreconstructed":list(LAYERS),
            "recommendation_status":"WITHHELD",
            "reason":"Approximate baseline; exact per-member troops, independent stat ledger, complex skills, and independent replay validation missing."}

def format_audit():
    r=reference_audit();lines=["**Replay Audit | offline / no AI tokens**",
    "Stored reference: RAC vs KOR. Observed outcome used only for scoring.",
    "**Recommendation gate: NOT VALIDATED**"]
    for side,x in zip(("Attacker","Defender"),r["comparison"]):
        e=x["removed_error_pct"]
        lines.append(f"{side}: actual residents {x['actual_residents']:,}; simulated {x['predicted_residents']:,}; difference {x['difference']:+,}; removed error {e:.2f}%" if e is not None else f"{side}: no observed removals; percentage N/A")
    v=r["visible_participant_checks"]
    lines.append(f"Visible participant totals {v['reconciled']}/{v['participants']}; injury split checks {v['row_matches']}/{v['rows']}. Not full army coverage.")
    from .troop_evidence import format_evidence
    lines.append(format_evidence())
    lines.append("The error above is a seeded-round hypothesis, NOT an exact replay. Legacy mean model retained separately for comparison.")
    lines.append("Missing replay evidence: "+", ".join(r["missing"])+".")
    lines.append("Passive ledger must be built from confirmed sources (unknown is not zero).")
    lines.append("Exact replay cannot be guaranteed: hidden RNG and publisher engine unavailable. Test on independent reports before recommending changes.")
    from .hypothesis import audit,format_hypotheses
    from .reference_lineup import reference_profiles
    lines.append(format_hypotheses(audit(reference_profiles(),ACTUAL_REMAINING)))
    return "\n".join(lines)

if __name__=="__main__":print(format_audit())
