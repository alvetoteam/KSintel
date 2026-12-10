"""Layout-aware OCR extraction for the report comparison pages.

Text geometry alone cannot identify unlabeled hero art or reliably map a
decimal displayed troop level to a hidden engine tier. Do not guess.
"""
import re

COUNT=re.compile(r"(?:\d{1,3}(?:,\d{3})+|\d{4,8}|0)")
LV=re.compile(r"(?i)lv\.?\s*(\d{1,2}(?:\.\d+)?)")

def _number(text):
    return int(text.replace(",","")) if COUNT.fullmatch(text) else None

def paired_counts(items,label):
    candidates=[]
    for t,p in items:
        if t.casefold().strip(" :")==label.casefold() and p:
            x,y,h=p
            left=[]; right=[]
            for s,q in items:
                if q and abs(q[1]-y)<=h*.8 and q[0]!=x:
                    n=_number(s)
                    if n is not None:
                        (left if q[0]<x else right).append((abs(q[0]-x),n))
            if left and right:
                candidates.append((min(left)[1],min(right)[1]))
    return candidates[0] if candidates and all(v==candidates[0] for v in candidates) else None

def troop_cards(items,width):
    # Only accept the actual comparison panel, not numbers in Battle Details.
    titles=[p for t,p in items if p and "troop power comparison" in t.casefold()]
    ends=[p for t,p in items if p and "stat bonuses" in t.casefold()]
    if not titles or not ends or not width: return []
    top=titles[0][1]; bottom=min((p[1] for p in ends if p[1]>top),default=0)
    if bottom<=top: return []
    cards=[]
    for t,p in items:
        m=LV.fullmatch(t)
        if not m or not p or not top<p[1]<bottom: continue
        x,y,h=p
        nearby=[]
        for s,q in items:
            if q and y<q[1]<min(bottom,y+4*h) and abs(q[0]-x)<width*.065:
                n=_number(s)
                if n is not None: nearby.append((abs(q[0]-x)+abs(q[1]-y),n))
        if nearby:
            cards.append({"side":"left" if x<width/2 else "right","x":round(x/width,3),"level":m.group(1),"count":min(nearby)[1]})
    cards.sort(key=lambda r:(r["side"],r["x"]))
    return cards

def summarize(pages):
    totals={tuple(p["squads"]) for p in pages if p.get("squads")}
    cards={}
    for p in pages:
        for c in p.get("troop_cards",[]):
            key=(c["side"],round(c["x"],1))
            if key in cards and (cards[key]["level"],cards[key]["count"])!=(c["level"],c["count"]):
                return ["**Troop comparison:** conflicting OCR cards; review images."]
            cards[key]=c
    lines=[]
    if len(totals)==1:
        a,b=next(iter(totals))
        lines.append(f"**Squad totals (left / right):** {a:,} / {b:,}")
    for side in ("left","right"):
        group=sorted((c for c in cards.values() if c["side"]==side),key=lambda c:c["x"])
        if group:
            total=sum(c["count"] for c in group)
            lines.append(f"**{side.title()} troop cards:** "+", ".join(f"{c['count']:,} Lv.{c['level']}" for c in group))
            if len(totals)==1:
                expect=next(iter(totals))[side=="right"]
                lines.append("Card total matches squad total." if expect==total else "Card total differs from squad total; incomplete or OCR mismatch.")
    if cards:
        lines.append("Displayed levels are retained; class/Truegold badges and engine tier mapping require confirmation.")
    return lines
