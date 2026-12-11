"""Tier-aware expected-value troop model using sourced community references.

Truegold is independent of the hidden base-tier label. Within each troop
class, groups are blended by count; relative shares stay constant during a
fight (an approximation, not exact mixed-tier loss ordering). No unsupported
decimal tier is extrapolated. Troop skill chances use expected values.
Sources: https://kingshotsim.com/rally-and-troops and
https://ks-toolkit.com/data/troops/{infantry,cavalry,archer}/.
"""
import json
import math
from pathlib import Path

TYPES=("infantry","cavalry","archer")
DATA=Path(__file__).parent/"data"
BASE={(r["type"],r["tier"]):r for r in json.loads((DATA/"troop_simulator_reference.json").read_text(encoding="utf-8"))["rows"]}
SKILLS=json.loads((DATA/"troop_skills_reference.json").read_text(encoding="utf-8"))["rows"]

def grade(tier):
    return int(tier[1:].split(".")[0])

def active_skill_rows(kind,tier,tg):
    out={}
    for row in SKILLS:
        if row["type"]==kind and grade(tier)>=row["min_tier"] and tg>=row["min_truegold"]:
            if row["name"] not in out or row["level"]>out[row["name"]]["level"]:
                out[row["name"]]=row
    return out

def active(kind,tier,tg):
    return {name:r["effect"] for name,r in active_skill_rows(kind,tier,tg).items()}

def factors(kind,tier,tg,roll_for=None):
    s=active(kind,tier,tg)
    pct=lambda x,k:x.get(k,0)/100
    def chance(row,name):
        p=pct(row,"chance_pct")
        return float(roll_for(name)<p) if roll_for else p
    offense=1.; protection=1.; bypass=0.; cavdef=1.
    if kind=="infantry":
        shield=s.get("Unyielding Shield",{})
        upgrade=s.get("Immortalists",{})
        protection=(1+pct(upgrade,"defense_up_pct"))/(1-chance(shield,"Unyielding Shield")*(pct(shield,"damage_reduction_pct")+pct(upgrade,"extra_shield_reduction_pct")))
        cavdef=1+pct(s.get("Bands of Steel",{}),"defense_up_pct")
    elif kind=="cavalry":
        lance=s.get("Assault Lance",{})
        ward=s.get("Warding Impaler",{})
        offense=1+chance(lance,"Assault Lance")*(lance.get("damage_multiplier",1)-1)
        protection=1/(1-chance(ward,"Warding Impaler")*(1-ward.get("incoming_damage_multiplier",1)))
        bypass=pct(s.get("Ambusher",{}),"chance_pct")
    else:
        volley=s.get("Volley",{})
        wind=s.get("Howling Wind",{})
        upgrade=s.get("Truegold Wind",{})
        offense=(1+chance(volley,"Volley")*(volley.get("attacks",1)-1))*(1+pct(upgrade,"base_attack_up_pct"))*(1+chance(wind,"Howling Wind")*(pct(wind,"extra_damage_pct")+pct(upgrade,"extra_wind_damage_pct")))
    return offense,protection,bypass,cavdef

def parse_groups(data,counts,tiers):
    rows=data.get("groups")
    if rows is None:
        tg=data.get("truegold",[0,0,0])
        if not isinstance(tg,list) or len(tg)!=3: raise ValueError("Use three Truegold grades")
        rows=[{"type":t,"tier":v,"truegold":g,"count":n} for t,v,g,n in zip(TYPES,tiers,tg,counts)]
    if not isinstance(rows,list) or not 1<=len(rows)<=60:
        raise ValueError("Use 1–60 troop groups")
    out={t:[] for t in TYPES}
    for r in rows:
        t,v,g,n=r["type"],r["tier"],r["truegold"],r["count"]
        if (t,v) not in BASE or type(g) is not int or not 0<=g<=10 or type(n) is not int or n<0:
            raise ValueError("Invalid troop group or unsupported base tier")
        if n: out[t].append((v,g,n))
    if tuple(sum(n for _,_,n in out[t]) for t in TYPES)!=tuple(counts):
        raise ValueError("Troop groups must match class totals")
    # Classes with zero initial troops need an explicit candidate tier and TG.
    default=data.get("truegold",[0,0,0])
    if not isinstance(default,list) or len(default)!=3 or any(type(g) is not int or not 0<=g<=10 for g in default):
        raise ValueError("Invalid default Truegold grades")
    return tuple(tuple(out[t]) or ((v,g,1),) for t,v,g in zip(TYPES,tiers,default))

def class_stats(kind,groups,bonus,roll_for=None,*,tg_base=False):
    total=sum(n for _,_,n in groups)
    atk=0.; invdef=0.; invcavdef=0.; bypass=0.
    for tier,tg,n in groups:
        q=BASE[kind,tier]; w=n/total
        if tg_base:
            from .troop_strength import resolve_base
            q=resolve_base(kind,tier,tg)
        off,protect,skip,cavdef=factors(kind,tier,tg,roll_for)
        a=q["attack"]*(1+bonus["attack"]/100)*q["lethality"]*(1+bonus["lethality"]/100)/100
        d=q["defense"]*(1+bonus["defense"]/100)*q["health"]*(1+bonus["health"]/100)/100
        atk+=w*a*off
        invdef+=w/(d*protect)
        invcavdef+=w/(d*protect*cavdef)
        bypass+=w*skip
    return atk,1/invdef,1/invcavdef,bypass

def round_class_stats(kind,groups,bonus,roll_for,*,tg_base=False):
    """Diagnostic per-class shared roll; exact mixed-group/attack scope unknown."""
    return class_stats(kind,groups,bonus,roll_for,tg_base=tg_base)
