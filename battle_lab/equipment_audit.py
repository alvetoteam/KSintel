"""Independent equipment reconciliation, not an extra damage multiplier.
Sources: https://kingshot.net/database/governor-charm
https://kingshot.net/database/governor-gear-infusion
https://ks-toolkit.com/data/gear/governor-gear/
https://kingshotsim.com/stat-bonuses
"""
from decimal import Decimal as D
from . import equipment,hero_comparison,loadout_reference
from .gear_math import governor_set
TYPES=("infantry","cavalry","archer")
STATS=("attack","defense","health","lethality")

def charm_bounds(level,step=None):
    _,levels=equipment.tables()
    if type(level) is not int or level not in levels:return None
    base=D(str(levels[level][0]))
    # Levels 5–10 have 1-point steps; 11–21 have 0.8-point steps.
    inc=D(1) if 5<=level<=10 else D(".8") if 11<=level<=21 else D(0)
    if step is None:return base,base+4*inc
    if type(step) is not int or not 0<=step<=4 or (inc==0 and step!=0):
        raise ValueError("Invalid charm intermediate step")
    val=base+inc*step
    return val,val

def audit(entries,heroes,observed=None):
    """Keep report values unchanged; partial sums are not complete player stats."""
    gov=equipment.collect(entries)
    h=hero_comparison.collect(heroes)
    sums={t:{s:D(0) for s in STATS} for t in TYPES}
    charm_upper={t:D(0) for t in TYPES}
    missing=[];details=[]
    seen={r["slot"] for r in gov}
    for slot in equipment.SLOTS:
        if slot not in seen:missing.append("Governor "+slot)
    for row in gov:
        v=equipment.piece_values(row); t=v["class"];slot=row["slot"]
        factor=v["infusion_multiplier"]
        if factor is None:missing.append(slot+" infusion")
        if row.get("partial_step") is None:missing.append(slot+" gear sub-step")
        for stat in ("attack","defense"):
            x=v[stat]
            if x is None:missing.append(slot+" "+stat);continue
            sums[t][stat]+=x*(factor if factor is not None else D(1))
        levels=row.get("charms")
        steps=row.get("charm_steps") or [None]*3
        for i,level in enumerate(levels or [None]*3):
            bounds=charm_bounds(level,steps[i])
            if bounds is None:missing.append(f"{slot} charm {i+1} level");continue
            lo,hi=bounds
            for stat in ("health","lethality"):sums[t][stat]+=lo
            charm_upper[t]+=hi-lo
            if lo!=hi:missing.append(f"{slot} charm {i+1} sub-step")
            details.append({"slot":slot,"charm":i+1,"level":level,"step":steps[i],"health_lethality_min":float(lo),"health_lethality_max":float(hi)})
    sets=governor_set(gov)
    if sets is None:missing.append("Governor set bonus")
    else:
        for t in TYPES:
            for stat in ("attack","defense"):sums[t][stat]+=sets[stat]
    seen_heroes={r["type"] for r in h}
    for t in TYPES:
        if t not in seen_heroes:missing.append(t+" hero loadout")
    for row in h:
        p=loadout_reference.hero_profile(row["name"],row["stars"],row["widget_level"],row["gear"])
        if p is None:missing.append(row["type"]+" hero stars/name/catalog");continue
        for s,x in p["troop_stats"].items():sums[p["type"]][s]+=D(str(x))
        missing.extend(row["type"]+" hero "+s for s in p["missing"])
    base={t:{s:float(v) for s,v in vals.items()} for t,vals in sums.items()}
    remainder={t:{s:round(observed[t][s]-base[t][s],4) for s in STATS} for t in TYPES} if observed else None
    return {"status":"partial_equipment_reconciliation" if missing else "equipment_subtotal_only",
            "known_reference_subtotals":base,"unread_charm_substep_max_extra":{t:float(v) for t,v in charm_upper.items()},
            "charm_details":details,"missing":missing,"observed_minus_subtotal":remainder,
            "note":"Remainder includes other stats and special bonus layers; never treat it as unexplained missing damage. No changes to observed battle stats."}

def format_audit(r):
    lines=["**Equipment reconciliation (not added to battle stats)**"]
    for t,stats in r["known_reference_subtotals"].items():
        lines.append(t.title()+": "+", ".join(f"{s} +{v:.2f}%" for s,v in stats.items())+f"; unread charm steps may add up to {r['unread_charm_substep_max_extra'][t]:.2f} points each HP/LTH.")
    if r.get("observed_minus_subtotal") is not None:
        lines.append("Report minus equipment subtotal (NOT a damage bonus):")
        for t,stats in r["observed_minus_subtotal"].items():lines.append(t.title()+": "+", ".join(f"{s} {v:+.2f} points" for s,v in stats.items()))
    if r["missing"]:lines.append("Missing/unverified: "+", ".join(r["missing"]))
    lines.append(r["note"])
    return "\n".join(lines)
