"""Layout-aware OCR extraction for the report comparison pages.

Text geometry alone cannot identify unlabeled hero art or reliably map a
decimal displayed troop level to a hidden engine tier. Do not guess.
"""
import re

COUNT=re.compile(r"(?:\d{1,3}(?:[,\s]\d{3})+|\d{1,8})")
LV=re.compile(r"(?i)lv\.?\s*(\d{1,2}(?:\.\d+)?)")

def _number(text):
    return int(re.sub(r"[,\s]","",text)) if COUNT.fullmatch(text) else None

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

def overview(items):
    # The central VICTORY/DEFEAT banner describes the report owner's side.
    # Never assume that the report owner is the attacker.
    headings=[p for t,p in items if p and t.casefold().strip()=="battle overview"]
    squads=paired_counts(items,"Squad")
    if not headings or not squads: return None
    labels=[p for t,p in items if p and t.casefold().strip(" :")=="squad"]
    if not labels: return None
    x,top,h=headings[0]
    bottom=labels[0][1]
    if bottom<=top: return None
    banners={re.sub(r"[^a-z]","",t.lower()) for t,p in items if p and top<p[1]<bottom and abs(p[0]-x)<=max(6*h,1)}
    outcomes=banners & {"victory","defeat"}
    if len(outcomes)!=1: return None
    return next(iter(outcomes))

def troop_cards(items,width):
    # Only accept the actual comparison panel, not numbers in Battle Details.
    titles=[p for t,p in items if p and "troop power comparison" in t.casefold()]
    ends=[p for t,p in items if p and "stat bonuses" in t.casefold()]
    if not titles or not ends or not width: return []
    top=titles[0][1]; bottom=min((p[1] for p in ends if p[1]>top),default=0)
    if bottom<=top: return []
    # The heading is centered in the screenshot; OCR may use resized coordinates.
    mid=titles[0][0]
    scale=2*mid if mid>0 else width
    cards=[]
    for t,p in items:
        m=LV.fullmatch(t)
        if not m or not p or not top<p[1]<bottom: continue
        x,y,h=p
        nearby=[]
        for s,q in items:
            if q and y<q[1]<min(bottom,y+5*h) and abs(q[0]-x)<scale*.058:
                n=_number(s)
                if n is not None and n>0:
                    nearby.append((abs(q[0]-x)*2+abs(q[1]-y),n,q))
        if nearby:
            _,n,q=min(nearby,key=lambda v:v[0])
            cards.append({"side":"left" if q[0]<mid else "right","x":round(q[0]/scale,3),"level":m.group(1),"count":n})
    cards.sort(key=lambda r:(r["side"],r["x"]))
    return cards

def reconcile(pages):
    totals={tuple(p["squads"]) for p in pages if p.get("squads")}
    total=next(iter(totals)) if len(totals)==1 else None
    choices={}
    for side in ("left","right"):
        # Reconcile full per-page readings, not rounded x positions across pages.
        candidates={}
        for p in pages:
            cards=sorted((c for c in p.get("troop_cards",[]) if c["side"]==side),key=lambda c:c["x"])
            unique=[]
            for c in cards:
                if unique and abs(c["x"]-unique[-1]["x"])<.025:
                    if (c["count"],c["level"])!=(unique[-1]["count"],unique[-1]["level"]):
                        unique=[]; break
                    continue
                unique.append(c)
            if not 1<=len(unique)<=3: continue
            key=tuple((c["count"],c["level"]) for c in unique)
            candidates[key]=candidates.get(key,0)+1
        expect=total[side=="right"] if total else None
        valid=[k for k in candidates if expect is not None and sum(n for n,_ in k)==expect]
        if len(valid)==1:
            choices[side]=(valid[0],True)
        elif len(valid)>1:
            choices[side]=(None,False)
        elif len(candidates)==1:
            choices[side]=(next(iter(candidates)),False)
        elif candidates:
            choices[side]=(None,False)
    return total,choices

def summarize(pages):
    total,choices=reconcile(pages)
    lines=[]
    if total:
        a,b=total
        lines.append(f"**Squad totals (left / right):** {a:,} / {b:,}")
        if a and b:
            stronger="Left" if a>=b else "Right"
            lines.append(f"{stronger} side has {100*(max(a,b)/min(a,b)-1):.1f}% more troops.")
    for side in ("left","right"):
        if side not in choices: continue
        group,verified=choices[side]
        if not group:
            lines.append(f"**{side.title()} troop cards:** conflicting readings; no unique match to squad total.")
            continue
        lines.append(f"**{side.title()} troop cards:** "+", ".join(f"{n:,} Lv.{lv}" for n,lv in group))
        lines.append("Card total matches squad total." if verified else "Card total unverified; incomplete or OCR mismatch.")
        if not verified and total:
            remaining=total[side=="right"]-sum(n for n,_ in group)
            if remaining>0:
                lines.append(f"Unaccounted troops: {remaining:,} (type and level unknown).")
        if verified and total:
            n=total[side=="right"]
            if n:
                lines.append("Card shares: "+" / ".join(f"{100*c/n:.1f}%" for c,_ in group))
    if choices:
        lines.append("Card order is visual; hero icons, troop classes and exact engine tiers still require confirmation.")
    return lines
