"""Experimental Kingshot PvP what-if model, not the publisher's engine.

Community model: https://kingshotsim.com/damage-formula
https://kingshotsim.com/skillmod
Official rules: https://centurygames.helpshift.com/hc/en/140-kingshot/faq/9125-combat-faq-1783436100/
Only explicitly supplied base tier labels and skill effects are used.
Truegold procs and mixed-tier blends are approximate; unknown leader skills are not modeled.
"""
import itertools
import json
import math
import random
import hashlib
from pathlib import Path
from .troop_model import parse_groups, class_stats, round_class_stats
from .hero_model import compile_leaders, match_effects, round_effects
from .formula_rules import multiplier,skill_families,damage as round_damage

TYPES=("infantry","cavalry","archer")
STATS=("attack","defense","lethality","health")
BASE={(r["type"],r["tier"]):r for r in json.loads(
    (Path(__file__).parent/"data"/"troop_simulator_reference.json").read_text(encoding="utf-8"))["rows"]}
# Fixed, level-five first Expedition skills. No probabilistic or troop-specific
# effects are guessed. Community op-code mapping, not official engine data.
JOINER_DATA=json.loads((Path(__file__).parent/"data"/"joiner_skills_reference.json").read_text(encoding="utf-8"))["rows"]
ALL_JOINER_DATA=JOINER_DATA
JOINER_DATA=[r for r in ALL_JOINER_DATA if r.get("status")!="unmodeled"]
JOINER_CHANCE={r["name"] for r in JOINER_DATA if r.get("chance_based")}
JOINERS={row["name"]:{int(op):values[-1] for op,values in row["effects"].items()} for row in JOINER_DATA}
JOINER_LEVELS={row["name"]:[{int(op):values[i] for op,values in row["effects"].items()} for i in range(5)] for row in JOINER_DATA}

def joiner_key(value):
    # Plain hero name preserves the old Lv.5 interface. "Name@3" is Lv.3.
    if not isinstance(value,str): raise ValueError("Invalid joiner")
    name,sep,level=value.partition("@")
    level=int(level) if sep else 5
    if name not in JOINER_LEVELS or not 1<=level<=5: raise ValueError("Unknown joiner or skill level")
    return name,level

def joiner_effect(value):
    name,level=joiner_key(value)
    return JOINER_LEVELS[name][level-1]

def active_joiner_effects(names):
    # Community hypothesis: duplicate chance skills of the same hero roll once.
    seen=set();out=[]
    for value in names:
        name,_=joiner_key(value)
        if name in JOINER_CHANCE and name in seen:continue
        seen.add(name);out.append(joiner_effect(value))
    return out

def valid_joiner(value):
    try: joiner_key(value); return True
    except (ValueError,TypeError): return False
OPS={101,102,103,111,112,113,201,202,203,211,212}
COUNTER={"infantry":"cavalry","cavalry":"archer","archer":"infantry"}

def effects(items):
    out={}
    for item in items:
        for code,value in item.items():
            code=int(code)
            value=float(value)
            if code not in OPS or not math.isfinite(value) or not 0<=value<=500:
                raise ValueError("Invalid modeled skill effect")
            out[code]=out.get(code,0)+value
    return out

def product(e,codes):
    return math.prod(1+e.get(c,0)/100 for c in codes)

def skillmod(a,b):
    return multiplier(a,b)

def observed_stats(rows):
    out=[{t:{} for t in TYPES} for _ in range(2)]
    for label,a,b in rows:
        parts=label.lower().split()
        if len(parts)!=2: continue
        t,s=parts
        t={"archers":"archer"}.get(t,t)
        s={"defence":"defense"}.get(s,s)
        if t not in TYPES or s not in STATS: continue
        for i,v in enumerate((a,b)):
            if s in out[i][t] and out[i][t][s]!=v:
                raise ValueError("Conflicting report stat rows")
            if not math.isfinite(v) or not -99<v<=20000:
                raise ValueError("Invalid report stat")
            out[i][t][s]=v
    if any(set(x[t])!=set(STATS) for x in out for t in TYPES):
        raise ValueError("All 12 paired stat rows are required")
    return out

def profile(data,stats,mode=None):
    counts=data["counts"]
    tiers=data["tiers"]
    if not isinstance(counts,list) or len(counts)!=3 or any(type(n) is not int or n<0 for n in counts) or not 0<sum(counts)<=10_000_000:
        raise ValueError("Use three troop counts, total 1 to 10 million")
    if not isinstance(tiers,list) or len(tiers)!=3 or any((t,v) not in BASE for t,v in zip(TYPES,tiers)):
        raise ValueError("Unknown base tier; use exact reference labels, not TG badges")
    names=data["joiners"]
    from .duration_skills import SUPPORTED_JOINERS,leader_specs
    if not isinstance(names,list) or len(names)>4 or any(not valid_joiner(n) for n in names):
        raise ValueError("Use up to four supported joiners (Name or Name@level)")
    # Require explicit acknowledgment of simplified leader effects. They must
    # not duplicate any visible report stat bonuses.
    leader=data["leader_effects"]
    if not isinstance(leader,dict): raise ValueError("leader_effects must be an object")
    effects([leader])
    compiled=(); omitted=(); leader_names=(); terror_levels=None
    if data.get("leaders") is not None:
        if leader or mode not in ("attacker","defender"):
            raise ValueError("Named leaders cannot be combined with manual leader effects; specify battle side")
        compiled,omitted=compile_leaders(data["leaders"],mode)
        leader_names=tuple(r["name"] for r in data["leaders"])
        sophia=next((r for r in data["leaders"] if r["name"]=="Sophia"),None)
        if sophia: terror_levels=tuple(sophia["levels"][1:3])
    from .stat_layers import prepare,apply_delta
    stats,stat_audit=prepare(stats,data.get("stat_source","report"),data.get("passive_sources"),data.get("visible_layers"))
    upgrades=data.get("gear_upgrades",[])
    if not isinstance(upgrades,list) or len(upgrades)>3:
        raise ValueError("Use at most three confirmed gear-only upgrades")
    if upgrades:
        from .loadout_reference import gear_upgrade_delta
        used=set()
        for change in upgrades:
            t,delta=gear_upgrade_delta(change["original"],change["replacement"])
            if t in used:raise ValueError("Duplicate troop class gear change")
            used.add(t)
            stats=apply_delta(stats,t,delta,data.get("visible_layers"))
        stat_audit["status"]="explicit_gear_delta_applied_through_confirmed_layers"
    return {"counts":tuple(counts),"tiers":tuple(tiers),"stats":stats,
            "joiners":tuple(names),"leader":leader,"groups":parse_groups(data,counts,tiers),"stat_audit":stat_audit,
            "compiled":compiled,"omitted":omitted,"leader_names":leader_names,"terror_levels":terror_levels,
            "duration_specs":leader_specs(data.get("leaders"),mode),
            "restrict_existing_classes":data.get("restrict_existing_classes") is True,"widget_audit":data.get("widget_audit")}

def keyed_roll(seed,side,round_number,key):
    """Stable common random numbers: removing one skill cannot reroll another."""
    raw=f"{seed}|{side}|{round_number}|{key}".encode()
    return int.from_bytes(hashlib.blake2b(raw,digest_size=8).digest(),"big")/2**64

def damage_deaths(damage):
    return math.ceil(damage)

def simulate(a,b,limit=1800,*,seed=0,legacy=False,terror_hypothesis=None,mechanics=None,trace_rounds=0):
    if type(trace_rounds) is not int or not 0<=trace_rounds<=10:raise ValueError("Trace 0–10 rounds")
    # Default: resolve troop strength before all combat arithmetic.
    # Explicit mechanics are retained solely for historical/sensitivity comparisons.
    mechanics=frozenset(("keyed_rolls","tg_base") if mechanics is None and not legacy else mechanics or ())
    if mechanics-{"keyed_rolls","discrete_bypass","fatigue","round_troop_procs","ambush_pity","yang_op101","yang_op103","tg_base","duration_refresh","duration_no_refresh"}:
        raise ValueError("Unknown diagnostic mechanics")
    if legacy and mechanics:raise ValueError("Legacy replay has fixed mechanics")
    if {"duration_refresh","duration_no_refresh"}<=mechanics:raise ValueError("Conflicting duration policies")
    duration_enabled=bool(mechanics & {"duration_refresh","duration_no_refresh"})
    if {"yang_op101","yang_op103"}<=mechanics:raise ValueError("Conflicting op hypotheses")
    # Seed is reproducible, not the actual game's unknown RNG state.
    rng=[random.Random(seed),random.Random(seed+1)]
    n=[list(a["counts"]),list(b["counts"])]
    p=[a,b]
    # Only used by offline hypothesis audit. No real activation odds are known.
    terror_rng=random.Random(seed+91827)
    terror_target=None
    if terror_hypothesis is not None:
        side,prob=terror_hypothesis
        if legacy or side not in (0,1) or prob not in (.1,.25,.5) or not p[side].get("terror_levels") or not p[side]["terror_levels"][0]:
            raise ValueError("Unverified Terror hypothesis requires eligible Sophia leader")
    strength=None
    if "tg_base" in mechanics:
        from .troop_strength import strength_ledger
        strength=[strength_ledger(x) for x in p]
    amin=min(map(sum,n))
    from .duration_skills import resolve as resolve_duration,joiner_specs,SUPPORTED_JOINERS
    extra_joiners=[[v for v in x["joiners"] if not valid_joiner(v)] for x in p]
    if any(extra_joiners) and (not duration_enabled or any(v.partition("@")[0] not in SUPPORTED_JOINERS for vs in extra_joiners for v in vs)):
        raise ValueError("Unsupported joiner: explicit duration diagnostic required")
    mods=[effects([x["leader"]]+active_joiner_effects([v for v in x["joiners"] if valid_joiner(v)])) for x in p]
    duration_state=[{},{}]
    duration_specs=[list(x.get("duration_specs",[]))+joiner_specs(extra_joiners[i]) for i,x in enumerate(p)]
    def directional_effects(resolved,s,t,u):
        return (effects([mods[s]]+match_effects(resolved[s],t,u)),
                effects([mods[1-s]]+match_effects(resolved[1-s],u,t)))
    def modifiers(resolved):
        return [[[skillmod(*directional_effects(resolved,s,t,u))
                 for u in TYPES] for t in TYPES] for s in (0,1)]
    resolved_rows=[x["compiled"] for x in p]
    sm=modifiers(resolved_rows) if legacy else None
    coeff=[[class_stats(t,g,x["stats"][t],tg_base="tg_base" in mechanics and bool(x["counts"][i])) for i,(t,g) in enumerate(zip(TYPES,x["groups"]))] for x in p]
    rounds=0
    trace=[]
    misses=[0,0]
    for rnd in range(limit):
        if not sum(n[0]) or not sum(n[1]): break
        incoming=[[0.0]*3 for _ in range(2)]
        tracing=rnd<trace_rounds
        hits=[]
        before=tuple(tuple(x) for x in n) if tracing else None
        incoming_factor=(1.,1.)
        if not legacy:
            resolved=[]
            for s,x in enumerate(p):
                compiled=x["compiled"]
                if "yang_op101" in mechanics or "yang_op103" in mechanics:
                    op=101 if "yang_op101" in mechanics else 103
                    compiled=tuple((op,*r[1:]) if len(r)>4 and r[-1]=="Yang:Ambush" else r for r in compiled)
                if "ambush_pity" in mechanics:
                    compiled=tuple((*r[:4],min(100,r[4]*(1+misses[s])),*r[5:]) if len(r)>4 and r[-1]=="Yang:Ambush" else r for r in compiled)
                roll=(lambda key,s=s: keyed_roll(seed,s,rnd+1,key)) if "keyed_rolls" in mechanics else None
                active,factor=round_effects(compiled,rnd+1,rng[s],roll_for=roll)
                if "ambush_pity" in mechanics:
                    ambush=next((r for r in compiled if len(r)>4 and r[-1]=="Yang:Ambush"),None)
                    if ambush is not None:
                        if roll is None:raise ValueError("Pity diagnostic requires keyed rolls")
                        misses[s]=0 if roll("Yang:Ambush")*100<ambush[4] else misses[s]+1
                if duration_enabled:
                    active+=resolve_duration(duration_specs[s],rnd+1,duration_state[s],lambda key,s=s:keyed_roll(seed,s,rnd+1,key),"duration_refresh" in mechanics)
                resolved.append((active,factor))
            resolved_rows=[x[0] for x in resolved]
            sm=modifiers(resolved_rows)
            incoming_factor=tuple(x[1] for x in resolved)
        if "round_troop_procs" in mechanics:
            coeff=[[round_class_stats(t,g,x["stats"][t],lambda key,s=s,t=t:keyed_roll(seed,s,rnd+1,t+":"+key),tg_base="tg_base" in mechanics and bool(x["counts"][i]))
                    for i,(t,g) in enumerate(zip(TYPES,x["groups"]))] for s,x in enumerate(p)]
        active_terror=None
        if terror_hypothesis is not None:
            owner,prob=terror_hypothesis
            # Hypothesis: every second turn marks the current front class;
            # following turn only, mark survives only if that class survives.
            if (rnd+1)%2==0:
                terror_target=next(i for i,v in enumerate(n[1-owner]) if v) if terror_rng.random()<prob else None
            elif terror_target is not None and n[1-owner][terror_target]:
                active_terror=(owner,terror_target)
                terror_target=None
            else:
                terror_target=None
        for side in (0,1):
            other=1-side
            front=next(i for i,v in enumerate(n[other]) if v)
            for i,num in enumerate(n[side]):
                if not num: continue
                targets=[(front,1.)]
                # Expected-value approximation, not independent RNG trials.
                attack,_,_,bypass=coeff[side][i]
                if i==1 and front!=2 and n[other][2] and bypass:
                    if "discrete_bypass" in mechanics:
                        targets=[(2 if keyed_roll(seed,side,rnd+1,"cavalry:Ambusher")<bypass else front,1.)]
                    else:targets=[(front,1-bypass),(2,bypass)]
                for j,weight in targets:
                    bonus=1.1 if COUNTER[TYPES[i]]==TYPES[j] else 1.
                    _,defense,cavdef,_=coeff[other][j]
                    terror_factor=1.
                    if active_terror==(side,j):
                        deathblow,annihilation=p[side]["terror_levels"]
                        # Stacking is a declared hypothesis, not an official formula.
                        terror_factor=(1+.15*annihilation)*(1+.4*deathblow if i==1 else 1.)
                    damage=round_damage(num,amin,attack,cavdef if i==1 else defense,bonus,sm[side][i][j],weight=weight,incoming=incoming_factor[other],terror=terror_factor,fatigue=1-rnd*.0001 if "fatigue" in mechanics else 1)
                    incoming[other][j]+=damage
                    if tracing:
                        own_effects,enemy_effects=directional_effects(resolved_rows,side,TYPES[i],TYPES[j])
                        hits.append({"skill_families":skill_families(own_effects,enemy_effects),"attacking_ops":own_effects,"target_ops":enemy_effects,"side":side,"from":TYPES[i],"to":TYPES[j],"attacking_count":num,"attack_per_troop":attack,"defense_per_troop":cavdef if i==1 else defense,"type_bonus":bonus,"skillmod":sm[side][i][j],"target_weight":weight,"incoming_factor":incoming_factor[other],"terror_factor":terror_factor,"expected_removed":damage})
        n=[[max(0,v-damage_deaths(incoming[s][i])) for i,v in enumerate(n[s])] for s in (0,1)]
        if tracing:trace.append({"round":rnd+1,"before":before,"hits":hits,"after":tuple(tuple(x) for x in n)})
        rounds+=1
    left,right=map(sum,n)
    winner="attacker" if left and not right else "defender" if right and not left else "draw" if not left and not right else "unresolved"
    return {"winner":winner,"remaining":(left,right),"class_remaining":tuple(tuple(x) for x in n),"rounds":rounds,"troop_strength":strength,"strength_first":strength is not None,"stat_audit":[x.get("stat_audit",{"source":"legacy"}) for x in p],"round_trace":trace,"duration_policy":next((x for x in ("duration_refresh","duration_no_refresh") if x in mechanics),None), "model":"legacy_mean" if legacy else "seeded_round_hypothesis","seed":None if legacy else seed}

def split(total,ratio):
    a=total*ratio[0]//100; b=total*ratio[1]//100
    return (a,b,total-a-b)

def score(r,side,total,enemy_total):
    return r["remaining"][side]/total-r["remaining"][1-side]/enemy_total

def candidates(p,pool):
    # Keep the actual lineup plus a small, diverse shortlist of fixed-skill
    # combinations. A pool lists actual available hero copies, not ownership guesses.
    if not isinstance(pool,list) or len(pool)>16 or any(not valid_joiner(h) for h in pool):
        raise ValueError("Joiner pool must contain at most 16 supported hero copies")
    combos={tuple(sorted(c)) for c in itertools.combinations(pool,min(4,len(pool)))}
    combos.add(tuple(p["joiners"]))
    def rank(c):
        e=effects([p["leader"]]+active_joiner_effects(c))
        return skillmod(e,{})*product(e,(111,112,113,201,202,203))
    current=tuple(p["joiners"])
    return [current]+[c for c in sorted(combos,key=lambda c:(-rank(c),c)) if c!=current][:3]

def optimize(a,b,side,pool):
    p=(a,b)[side]; enemy=(a,b)[1-side]
    total=sum(p["counts"]); et=sum(enemy["counts"])
    best=None
    # 10-point formation grid, current formation, and four candidate joiner sets.
    ratios=[(i,j,100-i-j) for i in range(10,101,10) for j in range(0,101-i,10)]
    formations={split(total,r) for r in ratios}
    if p.get("restrict_existing_classes"):
        ratios=[(i,j,100-i-j) for i in range(0,101,10) for j in range(0,101-i,10)]
        formations={split(total,r) for r in ratios if all(not r[k] or p["counts"][k] for k in range(3))}
        formations={f for f in formations if all(not f[k] or p["counts"][k] for k in range(3))}
    formations.add(p["counts"])
    for names in candidates(p,pool):
        for counts in sorted(formations):
            q={**p,"counts":counts,"joiners":names}
            r=simulate(q,b) if side==0 else simulate(a,q)
            value=score(r,side,total,et)
            if best is None or value>best[0]:
                best=(value,q,r)
    return best[1:]

def advise(rows,raw):
    """Report-side stats are used once; other effects explicitly supplied."""
    stats=observed_stats(rows)
    data=json.loads(raw) if isinstance(raw,str) else raw
    if data.get("confirm_left_attacker") is not True:
        raise ValueError("Confirm that the report's left column is attacker")
    a=profile(data["attacker"],stats[0],"attacker"); b=profile(data["defender"],stats[1],"defender")
    baseline=simulate(a,b)
    lines=["**Experimental what-if (not a win guarantee)**",
           "Baseline model: "+baseline["winner"].title(),
           "Modeled residents (attacker / defender): "+"/".join(f"{n:,}" for n in baseline["remaining"]),
           "Modeled removed troops (not classified injuries): "+"/".join(f"{sum(p['counts'])-n:,}" for p,n in zip((a,b),baseline["remaining"]))]
    if baseline["troop_strength"]:
        from .troop_strength import format_strength
        lines.insert(1,format_strength(baseline["troop_strength"]))
    for side,p,name in ((0,a,"attacker"),(1,b,"defender")):
        pool=data[name].get("joiner_pool",list(p["joiners"]))
        q,r=optimize(a,b,side,pool)
        ratio="/".join(f"{100*n/sum(q['counts']):.0f}" for n in q["counts"])
        heroes=", ".join(q["joiners"]) or "None"
        tiers=[v if not p.get("restrict_existing_classes") or p["counts"][i] else "not available" for i,v in enumerate(q["tiers"])]
        lines.append(f"**{name.title()} candidate:** {ratio} INF/CAV/ARC; {heroes}; tiers {' / '.join(tiers)}; model: {r['winner']}.")
        if p["leader_names"]:
            lines.append("Confirmed leaders: "+", ".join(p["leader_names"]))
        if p["omitted"]:
            lines.append("Unmodeled active skills: "+", ".join(p["omitted"]))
    lines.append("Limitations: seeded round leader procs, unverified timing/roll scope; expected-value joiner/TG procs; mixed-tier composition held proportional; unsupported tiers/leader skills omitted. No calibrated win probabilities.")
    return "\n".join(lines)
