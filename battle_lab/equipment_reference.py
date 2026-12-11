"""Offline, source-attributed numerical lookup; no combat-stat duplication."""
import json,re
from pathlib import Path
DATA=json.loads((Path(__file__).parent/"data"/"equipment_progression_reference.json").read_text())
GOV={(r["tier"],r["stars"],r["step"]):r for r in DATA["governor"]}
CHARMS={(r["level"],r["step"]):r for r in DATA["charms"]}
INFUSION={r["level"]:r for r in DATA["infusion"]}
HERO_GEAR={(r["rarity"],r["displayed_level"]):r for r in DATA["hero_gear"]}
HEROES=DATA["heroes"]

def governor(tier,stars,step=0):
    return GOV.get((str(tier).casefold(),stars,step))
def charm(level,step=0):
    return CHARMS.get((level,step))
def search_reference(query):
    q=query.casefold()
    docs=[]
    def add(label,value):docs.append((label,json.dumps(value,separators=(",",":"))))
    if re.search(r"\b(gear|charms?|widget|equipment|mastery|imbuement|infusion|عتاد|شارمز)\b",q):
        docs.append(("Equipment rules","Governor pieces: attack/defense, charms: health/lethality, hero pieces: health/lethality plus red Expedition milestones. Values already included in report Stat Bonuses; never add twice. Display power not damage. Unknown steps are not zero."))
    if "governor" in q or "gear" in q:
        m=re.search(r"\b(green|blue|purple|gold|red)(?:\s*t([1-6]))?\s*(?:(\d)\s*(?:star|★|\*)?)?",q)
        if m:
            tier=m[1]+(" t"+m[2] if m[2] else "")
            matches=[r for r in GOV.values() if r["tier"]==tier and (m[3] is None or r["stars"]==int(m[3]))]
            add("Governor [tier,stars,step,ATK,DEF,power]",[[r[k] for k in ("tier","stars","step","attack","defense","power")] for r in matches])
        else:docs.append(("Governor lookup","58 full grades + 128 intermediate stages; query exact color/T/stars to retrieve. Source: "+DATA["sources"]["governor"]))
    if re.search(r"\bcharms?\b",q):
        levels={int(n) for n in re.findall(r"\b(?:charms?|lv\.?|level)\s*(\d{1,2})\b",q)}
        if levels:
            add("Charm [level,step,HP/LTH]",[[r["level"],r["step"],r["health"]] for r in CHARMS.values() if r["level"] in levels])
        else:add("Charm full levels [level,HP/LTH]",[[r["level"],r["health"]] for r in CHARMS.values() if not r["step"]])
        docs.append(("Charm stages","Levels 5–10: +1 point per step; 11–21: +0.8, four steps each. Source: "+DATA["sources"]["charm"]))
    if any(w in q for w in ("hero gear","mastery","imbuement","enhancement")):
        docs.append(("Hero Gear numeric formulas","Epic primary=9+0.21*enhancement (0–80); Mythic=15+0.35*enhancement (0–100); Red=50+0.5*displayed enhancement (1–100). Mastery multiplier 1+0.1*level (0–20). Red +20 and +100 milestones add ATK to helm/chest, DEF to gloves/boots; +60 swaps; +40/+80 Conquest only. Source: "+DATA["sources"]["hero_gear"]))
    if "infusion" in q:
        docs.append(("Infusion","Per piece multiplier 1+0.015*level. 1–50 initially, another 10 levels every 84 days; first release Dec 7 2026 in oldest kingdoms. Never apply to earlier battles. Source: "+DATA["sources"]["infusion"]))
    for name,r in HEROES.items():
        if name.casefold() in q:
            add(name+" source "+r["source"],{"stars_ATK_DEF":[v["attack"] for v in r["stars"].values()],"widget_HP_LTH":[v["health"] for v in r["widget"]["levels"].values()],"widget_skill_levels":[v["skill_level"] for v in r["widget"]["levels"].values()]})
    return docs
