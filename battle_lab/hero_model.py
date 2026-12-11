"""Leader Expedition skills and widgets, using the full sourced roster; complex effects remain explicitly omitted.
Only verified input levels are used. Probabilistic/periodic simple skills use
mean contribution, not Monte Carlo. Complex triggers are listed as omitted.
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
                compiled.append((e["op"],v*chance/100*uptime,e.get("scope"),tuple(e.get("types",[]))))
    return tuple(compiled),tuple(omitted)

def match_effects(compiled,own,enemy):
    return [{op:v} for op,v,scope,types in compiled if scope is None or (scope=="own" and own in types) or (scope=="enemy" and enemy in types)]
