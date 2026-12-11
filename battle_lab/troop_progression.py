"""Read-only TG6–TG10 / T10–T11 combat reference; no extrapolation."""
import json
import re
from pathlib import Path
DATA=json.loads((Path(__file__).parent/"data"/"troop_progression_reference.json").read_text())
ROWS={(r["type"],r["tier"],r["truegold"]):r for r in DATA["rows"]}
def lookup(kind,tier,tg):
    try:return ROWS[kind,tier,tg]
    except KeyError:raise ValueError("No progression reference for "+str((kind,tier,tg))) from None
def search_reference(query):
    q=query.casefold()
    grades={int(x) for x in re.findall(r"(?:tg|truegold|gold)\s*(10|[6-9])\b",q)}
    tiers={"T"+x for x in re.findall(r"\bt(10|11)\b",q)}
    types={t for t,aliases in {"infantry":("infantry","inf"),"cavalry":("cavalry","cav"),"archer":("archer","archers","arc")}.items() if any(re.search(r"\b"+a+r"\b",q) for a in aliases)}
    if not grades and not tiers and not types and not re.search(r"\b(troops?|truegold)\b",q):return []
    # Compact per-class facts first, retain the distinction between display and combat stats.
    docs=[("Troop progression constraints","Tier and TG grade are independent. T11 needs War Academy unlock. Display A/D/H/L/Power is not engine input. Hidden A/H/D/L are community estimates; TG9/10 unknown. Do not invent coefficients or double-count.")]
    for kind in sorted(types or {"infantry","cavalry","archer"}):
        selected=[r for r in ROWS.values() if r["type"]==kind and (not grades or r["truegold"] in grades) and (not tiers or r["tier"] in tiers)]
        table=[[r["tier"],r["truegold"],list(r["display"].values()),[r["combat_base"][k] for k in ("attack","health","defense","lethality")] if r["combat_base"] else None] for r in selected]
        docs.append(("Troop progression "+kind+" [tier,TG,display A/D/H/L/P,hidden A/H/D/L]",json.dumps(table,separators=(",",":"))))
    return docs
