"""Read the special-bonus panel as historical evidence, not assumed buffs.
All values are signed percentage points. The game's panel says they are
included in Stat Bonuses; never add them again to an observed-stat replay.
Left/right are retained until roles are independently confirmed.
"""
import re
from decimal import Decimal

RULES={
    "squads attack bonus":("squad_attack","own","attack"),
    "squads defense bonus":("squad_defense","own","defense"),
    "squads lethality bonus":("squad_lethality","own","lethality"),
    "squads health bonus":("squad_health","own","health"),
    "enemy squads attack":("enemy_attack","enemy","attack"),
    "enemy squads defense":("enemy_defense","enemy","defense"),
    "enemy squads lethality":("enemy_lethality","enemy","lethality"),
    "enemy squads health":("enemy_health","enemy","health"),
    "defender squads attack":("defender_attack","defender","attack"),
    "defender squads defense":("defender_defense","defender","defense"),
    "defender squads lethality":("defender_lethality","defender","lethality"),
    "defender squads health":("defender_health","defender","health"),
    "rally squads attack":("rally_attack","attacker","attack"),
    "rally squads defense":("rally_defense","attacker","defense"),
    "rally squads lethality":("rally_lethality","attacker","lethality"),
    "rally squads health":("rally_health","attacker","health"),
}
# Pet effects are separate from ordinary squad boosts/penalties.
for stat in ("attack","defense","lethality","health"):
    RULES[f"{stat} bonus pet skill"]=(f"pet_{stat}","own",stat)
    RULES[f"enemy {stat} penalty pet"]=(f"pet_enemy_{stat}","enemy",stat)

def source_kind(key):
    if key.startswith("pet_"):return "pet_skill"
    if key.startswith("turret_"):return "turret"
    if key.startswith(("defender_","rally_")):return "role_bonus"
    return "ordinary_special_bonus"

PCT=re.compile(r"([+\-\u2212]?\s*\d{1,3}(?:\.\d{1,3})?)\s*%")

def normalize(t):
    return " ".join(re.sub(r"[^a-z ]","",t.casefold().replace("defence","defense")).split())

def read_panel(items):
    heading=[p for t,p in items if p and "notes on special bonuses" in normalize(t)]
    inclusion=any("stats bonuses include the following special bonuses" in normalize(t) or
                  "stat bonuses include the following special bonuses" in normalize(t) for t,p in items)
    if not heading and not inclusion:return None
    mid,top,h=heading[0] if heading else next(p for t,p in items if p and "include the following special bonuses" in normalize(t))
    entries={}; conflicts=set(); unread=[]
    for t,p in items:
        if not p or p[1]<=top:continue
        label=normalize(t)
        rule=RULES.get(label)
        # Turret can be split onto a second OCR line.
        if label.startswith("squads ") and "lethality" in label and (
            "from turret" in label or any(q and "from turret" in normalize(s) and abs(q[0]-p[0])<=3*p[2] and 0<q[1]-p[1]<=2.5*p[2] for s,q in items)):
            rule=("turret_lethality","own","lethality")
        if not rule:
            if ("squads" in label or "pet" in label) and any(k in label for k in ("attack","defense","lethality","health")) and abs(p[0]-mid)<4*p[2]:unread.append(t)
            continue
        key,target,stat=rule
        # Percentages in a two-line turret row align with its vertical center.
        row_y=p[1]
        if key=="turret_lethality":
            below=[q[1] for text,q in items if q and normalize(text)=="from turret" and abs(q[0]-p[0])<=3*p[2] and 0<q[1]-p[1]<=2.5*p[2]]
            if below:row_y=(p[1]+min(below))/2
        values=[[],[]]
        for s,q in items:
            if not q or abs(q[1]-row_y)>max(p[2],q[2])*.8:continue
            m=PCT.fullmatch(s.strip())
            if not m or abs(q[0]-mid)<3*p[2]:continue
            v=Decimal(m[1].replace(" ","").replace("\u2212","-"))
            if abs(v)>500:continue
            values[q[0]>mid].append((abs(q[1]-row_y),v))
        if any(not x for x in values):unread.append(t);continue
        a,b=[min(x)[1] for x in values]
        # A positive reduction or negative own bonus is not silently corrected.
        if (target=="enemy" and (a>0 or b>0)) or (target!="enemy" and (a<0 or b<0)):
            unread.append(t);continue
        row={"key":key,"source":source_kind(key),"stat":stat,"target":target,"left":float(a),"right":float(b),"label":t}
        if key in entries and any(entries[key][s]!=row[s] for s in ("left","right")):conflicts.add(key)
        entries[key]=row
    return {"included_in_stat_bonuses":inclusion,"rows":[r for k,r in entries.items() if k not in conflicts],
            "conflicts":sorted(conflicts),"unread":list(dict.fromkeys(unread))}

def merge_panels(pages):
    panels=[p["special_bonuses"] for p in pages if p.get("special_bonuses") is not None]
    if not panels:return None
    entries={};conflicts=set();unread=[]
    for p in panels:
        conflicts.update(p["conflicts"]);unread.extend(p["unread"])
        for r in p["rows"]:
            k=r["key"]
            if k in entries and any(entries[k][s]!=r[s] for s in ("left","right")):conflicts.add(k)
            entries[k]=r
    return {"included_in_stat_bonuses":all(p["included_in_stat_bonuses"] for p in panels),
            "rows":[r for k,r in entries.items() if k not in conflicts],
            "conflicts":sorted(conflicts),"unread":list(dict.fromkeys(unread))}

def effects_by_role(panel,left_role):
    """Record owner and destination separately. No stacking formula presumed."""
    if left_role not in ("attacker","defender"):raise ValueError("Confirm left role")
    roles=(left_role,"defender" if left_role=="attacker" else "attacker")
    out=[]
    for r in panel["rows"]:
        for i,col in enumerate(("left","right")):
            owner=roles[i];target=r["target"]
            dest=roles[1-i] if target=="enemy" else owner if target=="own" else target
            v=r[col]
            if target in roles and owner!=target and v!=0:raise ValueError("Role-specific bonus conflicts with role")
            out.append({"key":r["key"],"source":source_kind(r["key"]),"owner":owner,"recipient":dest,"stat":r["stat"],"percent":v,"active":v!=0})
    return out

def format_panel(panel):
    if panel is None:return []
    lines=["**Special Bonuses at battle time | left / right**"]
    for r in panel["rows"]:
        lines.append(f"{r['key'].replace('_',' ').title()}: {r['left']:+g}% / {r['right']:+g}%")
    lines.append("0% = inactive for this row; missing = unknown. Enemy rows target the opposite army. Pet Skill and Pet Penalty rows are recorded separately from ordinary bonuses. Individual pet identity is not inferred.")
    if panel["included_in_stat_bonuses"]:lines.append("Already included in observed Stat Bonuses; do not add again.")
    else:lines.append("Inclusion notice not verified; do not apply automatically.")
    if panel["conflicts"] or panel["unread"]:lines.append("Unverified/conflicting rows: "+", ".join(panel["conflicts"]+panel["unread"]))
    return lines
