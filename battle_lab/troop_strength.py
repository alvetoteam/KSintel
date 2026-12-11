"""Strength-first combat preparation; display power never enters damage arithmetic."""
from .troop_model import TYPES,BASE,active_skill_rows,factors
from .troop_progression import ROWS

def resolve_base(kind,tier,tg):
    if tg==0:return dict(BASE[kind,tier])
    row=ROWS.get((kind,tier,tg))
    if row is None or row["combat_base"] is None:
        raise ValueError(f"Missing hidden base coefficients: {kind} {tier} TG{tg}; cannot calculate reliable damage")
    return dict(row["combat_base"])

def strength_ledger(profile):
    result={"classes":[],"total_troops":sum(profile["counts"]),"display_power":0,"missing_display_power":False,"base_status":"community_estimates","composition_status":profile.get("composition_status","supplied_profile_not_independently_verified")}
    for i,kind in enumerate(TYPES):
        n=profile["counts"][i]
        if not n:continue
        groups=profile["groups"][i]
        # For a what-if formation the supplied group proportions are retained.
        # Scale the reporting totals consistently with the requested class count.
        denom=sum(g[2] for g in groups)
        rows=[]
        for tier,tg,count in groups:
            if not count:continue
            base=resolve_base(kind,tier,tg)
            ref=ROWS.get((kind,tier,tg))
            weight=count/denom
            power=ref["display"]["power"] if ref else None
            if power is None:result["missing_display_power"]=True
            else:result["display_power"]+=n*weight*power
            active=active_skill_rows(kind,tier,tg)
            skills=[{"name":name,"level":r["level"],"effect":r["effect"]} for name,r in active.items()]
            if ref and ref["skills"]!=skills:
                raise ValueError(f"Troop skill reference mismatch: {kind} {tier} TG{tg}")
            off,protect,bypass,cavdef=factors(kind,tier,tg)
            rows.append({"tier":tier,"truegold":tg,"count_weight":weight,"base":base,
                         "display_power_per_troop":power,"eligible_skills":skills,
                         "expected_skill_factors":{"offense":off,"protection":protect,"archer_bypass":bypass,"defense_vs_cavalry":cavdef}})
        weighted={s:sum(r["base"][s]*r["count_weight"] for r in rows) for s in ("attack","defense","health","lethality")}
        result["classes"].append({"type":kind,"count":n,"groups":rows,"weighted_base":weighted})
    result["display_power"]=None if result["missing_display_power"] else round(result["display_power"])
    return result

def format_strength(ledger):
    lines=["**Troop strength first | base coefficients before buffs**"]
    for side,r in zip(("Attacker","Defender"),ledger):
        lines.append(side+": "+str(r["total_troops"])+" troops; composition "+r["composition_status"]+"; display power "+(f"{r['display_power']:,}" if r["display_power"] is not None else "unknown"))
        for c in r["classes"]:
            b=c["weighted_base"]
            groups=", ".join(f"{g['tier']} TG{g['truegold']} ({g['count_weight']:.1%})" for g in c["groups"])
            lines.append(f"{c['type']} {c['count']:,}: {groups}; base ATK {b['attack']:.1f}, HP {b['health']:.1f}, DEF {b['defense']:.1f}, LTH {b['lethality']:.1f}")
            for g in c["groups"]:
                lines.append(f"  {g['tier']} TG{g['truegold']} eligible skills: "+", ".join(f"{s['name']} L{s['level']}" for s in g["eligible_skills"]))
    lines.append("Display power is descriptive only. Report stat percentages and eligible skills are applied after resolving base coefficients. Absent troop classes do not attack. Community coefficients, not official engine.")
    return "\n".join(lines)
