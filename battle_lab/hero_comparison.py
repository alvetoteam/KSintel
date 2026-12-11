"""Structured Hero Comparison observations. Never invent a skill level from stars."""
import json
from pathlib import Path
from functools import lru_cache
from .hero_model import CATALOG
from .gear_math import hero_primary_bonus, widget_skill_level
from . import loadout_reference as reference

TYPES=("infantry","cavalry","archer")
SLOTS=("helmet","gloves","armor","boots")
STATS={"helmet":"Lethality","gloves":"Health","armor":"Health","boots":"Lethality"}
ROOT=Path(__file__).parent/"data"

@lru_cache(maxsize=1)
def roster():
    return {h["name"].casefold():h for h in json.loads((ROOT/"hero_roster_reference.json").read_text())["heroes"]}

def number(n,lo,hi):
    return n if type(n) is int and lo<=n<=hi else None

def gear_piece(row):
    if not isinstance(row,list) or len(row)!=3: return None
    color=row[0].strip().casefold() if isinstance(row[0],str) else None
    if color not in ("gray","grey","green","blue","purple","gold","red"): color=None
    plus=number(row[1],0,200)
    lv=number(row[2],0,20)
    return [color,plus,lv] if any(v is not None for v in (color,plus,lv)) else None

def read_hero(row):
    if not isinstance(row,dict) or row.get("type") not in TYPES: return None
    typ=row["type"]
    name=row.get("name")
    record=roster().get(name.strip().casefold()) if isinstance(name,str) else None
    name=record["name"] if record and record["type"]==typ else None
    levels=row.get("skills")
    levels=[number(n,0,5) for n in levels] if isinstance(levels,list) and len(levels) in (2,3) else None
    gear=row.get("gear")
    gear={s:gear_piece(gear.get(s)) for s in SLOTS} if isinstance(gear,dict) else {}
    return {"type":typ,"name":name,"hero_level":number(row.get("hero_level"),1,80),
            "stars":number(row.get("stars"),0,5),"widget_level":number(row.get("widget_level"),0,10),
            "skills":levels,"gear":gear}

def collect(rows):
    groups={}
    for row in rows:
        r=read_hero(row)
        if r: groups.setdefault(r["type"],[]).append(r)
    result=[]
    def one(values):
        known=[v for v in values if v is not None]
        return known[0] if known and all(v==known[0] for v in known) else None
    for typ in TYPES:
        entries=groups.get(typ)
        if not entries: continue
        merged={k:one([r[k] for r in entries]) for k in ("name","hero_level","stars","widget_level","skills")}
        merged["type"]=typ
        merged["gear"]={s:one([r["gear"].get(s) for r in entries]) for s in SLOTS}
        result.append(merged)
    return result

def format_heroes(rows):
    result=collect(rows)
    if not result: return []
    lines=["**Hero Comparison (provisional visual readings)**"]
    for r in result:
        name=r["name"] or "Portrait unconfirmed"
        lv=r["hero_level"]; stars=r["stars"]; widget=r["widget_level"]
        lines.append(f"{r['type'].title()} | {name} | Lv.{lv if lv is not None else '?'} | Stars {stars if stars is not None else '?'} | Widget +{widget if widget is not None else '?'}")
        gear=[]
        for slot in SLOTS:
            g=r["gear"].get(slot)
            if g:
                color,plus,level=g
                result=reference.equipment_stats(r["type"],slot,color,plus,level)
                absolute=reference.absolute_level(color,plus)
                if result:
                    extra=" ["+", ".join(f"{k} +{v:.2f}%" for k,v in result["stats"].items())+"; "+("power "+f"{result['power']:,}" if result["power"] is not None else "power unknown")+"]"
                else: extra=" [stat not verified]"
                if absolute is not None: extra+=f" [enhancement {absolute}; mastery {level if level is not None else '?'}]"
                gear.append(f"{slot.title()} ({STATS[slot]}) {color or '?'} +{plus if plus is not None else '?'} Lv.{level if level is not None else '?'}"+extra)
        if gear: lines.append("; ".join(gear))
        sourced=reference.load()["heroes"].get(r["name"])
        modeled=CATALOG.get(r["name"])
        if sourced:
            levels=r["skills"] or []
            skills=[]
            for index,s in enumerate(sourced["expedition"]):
                n=levels[index] if index<len(levels) else None
                skills.append(s["name"]+" Lv."+str(n if n is not None else "?")+((" ["+s["levels"][n-1]+"]") if n and 1<=n<=5 else ""))
            lines.append("Expedition: "+", ".join(skills))
            if sourced["widget"]:
                n=widget_skill_level(widget)
                names=", ".join(s["name"] for s in sourced["widget"]["expedition"])
                lines.append(f"Exclusive Expedition: {names} | skill Lv.{n if n is not None else '?'} (activation not inferred)")
            p=reference.hero_profile(r["name"],stars,widget,r["gear"])
            if p:
                lines.append(("Equipment/passive contribution" if p["complete"] else "Partial equipment/passive contribution")+": "+", ".join(f"{k} +{v:.2f}%" for k,v in p["troop_stats"].items())+". Full Hero Power unknown.")
                if p["missing"]:lines.append("Missing: "+", ".join(p["missing"]))
            if not modeled:lines.append("Skill data available; PvP effect mapping not yet implemented.")
        elif modeled:
            levels=r["skills"] or []
            lines.append("Expedition: "+", ".join(s["name"]+" Lv."+str(levels[i] if i<len(levels) and levels[i] is not None else "?") for i,s in enumerate(modeled["skills"])))
            if modeled.get("widget"):
                n=widget_skill_level(widget)
                lines.append("Exclusive Expedition: "+modeled["widget"]["name"]+" | skill Lv."+str(n if n is not None else "?"))
        else:
            lines.append("Expedition effects unavailable until identity and sourced skill catalog are confirmed.")
        if not r["skills"] or any(n is None for n in r["skills"]):
            lines.append("Expedition skill levels not visible; do not assume max from stars.")
    lines.append("Source gear estimates separate enhancement, mastery, and attained red milestones. Never add equipment/passive contributions again to report Stat Bonuses. PvP effect mapping and automatic portrait identification remain incomplete.")
    return lines
