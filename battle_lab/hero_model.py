"""Leader Expedition skills and widgets, using the full sourced roster; complex effects remain explicitly omitted.
Only verified input levels are used. Probabilistic/periodic simple skills use
a legacy mean contribution for inspection and a seeded per-round model for replay.
Complex triggers are listed as omitted; timing/roll scope remain hypotheses.
Visible stat bonuses are NOT changed automatically by this module.
"""
import json
from pathlib import Path

CATALOG={h["name"]:h for h in json.loads((Path(__file__).parent/"data"/"leader_skills_reference.json").read_text(encoding="utf-8"))["heroes"]}
TYPES=("infantry","cavalry","archer")

def compile_leaders(entries,mode):
    if not isinstance(entries,list) or len(entries)!=3:
        raise ValueError("Provide three confirmed leaders, one per troop class")
    compiled=[]; omitted=[]; used=set()
    for entry in entries:
        h=CATALOG.get(entry["name"])
        if not h or h["type"] in used:
            raise ValueError("Unknown leader or duplicate troop class")
        used.add(h["type"])
        levels=entry["levels"]; widget=entry.get("widget",0)
        if not isinstance(levels,list) or len(levels) not in (len(h["skills"]),3) or any(type(n) is not int or not 0<=n<=5 for n in levels) or any(levels[len(h["skills"]):]) or type(widget) is not int or not 0<=widget<=5:
            raise ValueError("Leader skill and widget skill levels must be 0–5")
        if widget and not h.get("widget"):raise ValueError("Hero has no exclusive widget")
        for s,l in list(zip(h["skills"],levels))+([(h["widget"],widget)] if h.get("widget") else []):
            if not l or s.get("mode",mode)!=mode:
                continue
            if s.get("unmodeled"):
                omitted.append(h["name"]+": "+s["name"])
                continue
            for e in s["effects"]:
                v=e["values"][l-1]
                chance=e.get("chance",100)
                chance=chance[l-1] if isinstance(chance,list) else chance
                uptime=e.get("duration",1)/e.get("period",1)
                # Multi-round chance effects are not supported (explicit omitted above).
                compiled.append((e["op"],v,e.get("scope"),tuple(e.get("types",[])),
                                 chance,e.get("duration",1),e.get("period",1),
                                 h["name"]+":"+s["name"]))
    return tuple(compiled),tuple(omitted)

def match_effects(compiled,own,enemy):
    """Legacy inspection of mean effects or matching already-resolved effects."""
    out=[]
    for row in compiled:
        op,v,scope,types=row[:4]
        if scope is not None and not (scope=="own" and own in types or scope=="enemy" and enemy in types):
            continue
        if len(row)>4:
            chance,duration,period,_=row[4:]
            v=v*chance/100*duration/period
        out.append({op:v})
    return out

def round_effects(compiled,round_number,rng,*,roll_for=None):
    """Resolve one round, sharing a roll across the effects of a skill.
    Periodic effects start at their first stated period; precise trigger phase,
    roll scope and the ordering of concurrent skills are not publisher-verified.
    Arcane Pact is modeled as direct damage reduction, not a flat stat bonus.
    Terror requires target state and unknown proc odds; remains omitted.
    """
    if round_number<1: raise ValueError("Rounds are one-based")
    rolls={}; active=[]; incoming_factor=1.
    for row in compiled:
        if len(row)==4:
            active.append(row)
            continue
        op,v,scope,types,chance,duration,period,key=row
        if round_number<period or (round_number-period)%period>=duration:
            continue
        if chance<100:
            if key not in rolls: rolls[key]=(roll_for(key) if roll_for else rng.random())*100<chance
            if not rolls[key]: continue
        if key=="Sophia:Arcane Pact":
            incoming_factor*=1-v/100
        else:
            active.append((op,v,scope,types))
    return tuple(active),incoming_factor
