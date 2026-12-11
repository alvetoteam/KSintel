"""Troop report evidence: aggregate displayed levels are not exact troop groups.
Never assign a side's displayed TG badge to every participant.
Source: the RAC/KOR report dated 2026-12-05, troop comparison and four expanded participant panels.
Initial group counts from a historical participant panel = losses + injured + lightly injured + residents.
Kills are excluded. The actual result is not used to tune combat coefficients.
"""
from .adviser import TYPES
from .replay_audit import reconcile_members

AGGREGATE=(
    (("infantry","10.8",7,650333),("cavalry","10.4",7,226226),("archer","10.7",7,524503)),
    (("infantry","10.8",8,517587),("cavalry","10.4",8,506479)),
)
# Roman numerals X/XI and TG badges visually confirmed on the expanded cards.
# Anonymous local fixture IDs; each row is type, tier, TG, initial count.
MEMBERS=(
    (("A1",164710,(("infantry","T11",8,54903),("cavalry","T10",8,54903),("archer","T11",8,54904))),
     ("A2",211872,(("infantry","T11",8,105937),("cavalry","T11",8,21187),("archer","T11",8,84748)))),
    (("D1",96610,(("infantry","T11",8,17213),("cavalry","T10",8,79397))),
     ("D2",123218,(("infantry","T11",8,76858),("cavalry","T10",8,46360)))),
)

def audit():
    out=[]
    for cards,members in zip(AGGREGATE,MEMBERS):
        counts={t:n for t,lv,tg,n in cards}
        rows=[{"id":mid,"initial":n,"groups":[{"type":t,"tier":v,"truegold":g,"count":c} for t,v,g,c in gs]} for mid,n,gs in members]
        a=reconcile_members(rows,sum(counts.values()))
        known={t:sum(r["count"] for r in a["groups"] if r["type"]==t) for t in TYPES}
        if any(known[t]>counts.get(t,0) for t in TYPES):raise ValueError("Member counts exceed report card")
        a.update(cards=[{"type":t,"display_level":lv,"display_truegold":tg,"count":n} for t,lv,tg,n in cards],
                 missing_by_class={t:counts.get(t,0)-known[t] for t in TYPES})
        out.append(a)
    return out

def format_evidence():
    lines=["**Troop evidence | original report**"]
    for name,a in zip(("Attacker","Defender"),audit()):
        lines.append(name+": "+", ".join(f"{x['type']} Lv.{x['display_level']} / TG{x['display_truegold']} / {x['count']:,}" for x in a["cards"]))
        lines.append(f"Exact expanded groups: {a['accounted']:,} / {a['accounted']+a['unaccounted']:,}. Unaccounted: {a['unaccounted']:,}.")
        for r in a["groups"]:lines.append(f"{r['type']} {r['tier']} TG{r['truegold']}: {r['count']:,}")
    lines.append("Aggregate display levels and badges are preserved; no automatic T10/T11 mixture or uniform TG assignment. Exact replay withheld until complete groups and combat coefficients are known.")
    return "\n".join(lines)

if __name__=="__main__":print(format_evidence())
