"""Conservative report observations, not a validated simulation."""
import re
import math
from .layout import paired_counts, troop_cards, summarize, overview
from .special_bonuses import read_panel,merge_panels,format_panel
from .battle_event import detect,format_event

PERCENT=re.compile(r"(?<![\d.])([+-]?\d{1,6}(?:\.\d{1,3})?)\s*%")
LABEL=re.compile(r"\b(infantry|cavalry|archers?)\s+(attack|defense|defence|health|lethality)\b",re.I)
HEROES=("Amadeus","Zoe","Hilde","Eric","Alcar","Margot","Rosa","Howard","Long Fei","Thrud","Jabel","Petra","Saul","Gordon","Helga","Edwin","Jaeger","Fahd","Marlin","Quinn","Vivian","Amane","Chenko","Yeonwoo","Diana","Forrest","Seth","Olive","Triton","Sophia","Yang","Charles","Ava","Wee","Woo","Diego","Liz","Luna")

def center(box):
    try:
        if not isinstance(box,list) or len(box)!=4:
            return None
        x=sum(float(p[0]) for p in box)/4
        y=sum(float(p[1]) for p in box)/4
        h=max(float(p[1]) for p in box)-min(float(p[1]) for p in box)
        if not all(math.isfinite(v) for v in (x,y,h)) or h<=0:
            return None
        return x,y,h
    except (ValueError,TypeError,IndexError,OverflowError):
        return None

def interpret(boxes,image_width=None):
    items=[]
    for b in boxes[:2000]:
        if not isinstance(b,dict) or not isinstance(b.get("text"),str):
            continue
        text=" ".join(b["text"].split())[:200]
        if text:
            items.append((text,center(b.get("box"))))
    raw=" ".join(t for t,_ in items)
    lower=raw.lower()
    kind="scout" if re.search(r"\bscout(?:ing)? report\b",lower) else "battle" if re.search(r"\bbattle (?:report|overview)\b|\bvictory\b|\bdefeat\b",lower) else "unknown"
    wins=set()
    for t,_ in items:
        for m in re.finditer(r"\b(attacker|defender)\s*[:\-]?\s*(victory|won|wins|defeat|lost)\b",t,re.I):
            side,outcome=m.group(1).lower(),m.group(2).lower()
            wins.add(side if outcome in ("victory","won","wins") else ("defender" if side=="attacker" else "attacker"))
    names=[h for h in HEROES if any(t.casefold()==h.casefold() for t,_ in items)]
    observations=[]
    for text,pos in items:
        match=LABEL.fullmatch(text.strip(" :"))
        if not match or pos is None:
            continue
        x,y,h=pos
        left=[]
        right=[]
        for t,p in items:
            if p is None or abs(p[1]-y)>h*0.6 or p[0]==x:
                continue
            n=PERCENT.fullmatch(t)
            if n:
                (left if p[0]<x else right).append((abs(p[0]-x),float(n.group(1))))
        if left and right:
            a=min(left)[1]
            b=min(right)[1]
            observations.append((match.group(1).title()+" "+match.group(2).title(),a,b))
    special=read_panel(items)
    return {"battle_event":detect([t for t,_ in items]),"special_bonuses":special,"kind":kind,"winners":sorted(wins),"heroes":names,"observations":observations,"text_count":len(items),"preview":[t for t,_ in items[:15]],"squads":paired_counts(items,"Squad"),"troop_cards":troop_cards(items,image_width),"overview_outcome":overview(items),"is_overview":any(t.casefold().strip()=="battle overview" for t,_ in items),"outcomes":{label:pair for label in ("Losses","Injured","Lightly Injured","Residents") if (pair:=paired_counts(items,label)) is not None},"sections":[label for label in ("battle details","governor gear","governor charm","hero comparison","troop power comparison","stat bonuses") if label in lower]}

def format_report(pages,total,errors=0,simulation=None):
    kinds={p["kind"] for p in pages if p["kind"]!="unknown"}
    wins={v for p in pages for v in p["winners"]}
    heroes=sorted({h for p in pages for h in p["heroes"]})
    rows=sorted({tuple(r) for p in pages for r in p["observations"]})
    lines=[f"**Pages read:** {len(pages)}/{total}"+(f" • {errors} failed" if errors else ""),
           "**Report type:** "+(next(iter(kinds)).title() if len(kinds)==1 else "Unconfirmed / mixed")]
    if kinds=={"battle"} and len(wins)==1:
        lines.append("**OCR result:** "+next(iter(wins)).title()+" victory (explicit label detected; verify in report).")
    elif kinds=={"battle"} and not wins and len({p["overview_outcome"] for p in pages if p.get("overview_outcome")})==1:
        outcome=next(p["overview_outcome"] for p in pages if p.get("overview_outcome"))
        lines.append("**Winner:** "+("Left / report owner" if outcome=="victory" else "Right / opponent")+" (Battle Overview banner).")
    else:
        lines.append("**Winner:** Not reliably identified.")
    lines.extend(summarize(pages))
    if heroes:
        lines.append("**Hero names detected:** "+", ".join(heroes)+" (side not verified)")
    if rows:
        lines.append("**Visible stat differences — left / right columns**")
        for label,a,b in rows[:18]:
            lines.append(f"{label}: {a:g}% / {b:g}% • gap {abs(a-b):g} pp")
        # Describe observed advantages, not a causal conclusion.
        from .adviser import observed_stats, TYPES, STATS
        try:
            a,b=observed_stats(rows)
            for stat in STATS:
                left=sum(a[t][stat]>b[t][stat] for t in TYPES)
                right=sum(b[t][stat]>a[t][stat] for t in TYPES)
                if left or right:
                    lines.append(f"{stat.title()} advantage: left {left}/3, right {right}/3.")
        except ValueError:
            pass
        lines.append("Observed advantages are not proof of cause; attack/defense roles require confirmation.")
    else:
        lines.append("No reliably paired stat rows detected.")
    lines.append(format_event(pages))
    lines.extend(format_panel(merge_panels(pages)))
    if simulation and kinds=={"battle"}:
        from .adviser import advise
        try:
            lines.append(advise(rows,simulation))
        except (ValueError,KeyError,TypeError,OverflowError):
            lines.append("**Simulation unavailable:** Invalid or incomplete confirmed profile / stat rows.")
    else:
        lines.extend(["**Analysis status:** OCR observations only.",
                      "Simulation needs confirmed troop engine tiers, Truegold, active hero skills and attacker/defender roles. These cannot be reliably recovered from OCR text alone yet."])
    return "\n".join(lines)[:6500]
