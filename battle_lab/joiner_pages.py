"""Battle Details participant evidence. First portrait only, not leader kits.
No assumption about active four, skill level, or unseen/collapsed portraits.
"""
from .hero_model import CATALOG
import unicodedata
def short(v,n=100):
    return " ".join(v.split())[:n] if isinstance(v,str) and v.strip() else None
def integer(v,a,b):
    return v if type(v) is int and a<=v<=b else None
def name_key(v):
    return unicodedata.normalize("NFKC",v).casefold()
def read_page(data,assigned=None):
    if not isinstance(data,dict) or assigned not in (None,"attacker","defender"):raise ValueError("Invalid participant page")
    visible=data.get("visible_role")
    visible=visible if visible in ("attacker","defender") else None
    role=assigned or visible
    conflict=bool(assigned and visible and assigned!=visible)
    # Require an explicit Battle Details panel. Assignment alone does not prove the image type.
    if data.get("page_type")!="battle_details":return {"role":role,"rows":[],"issue":"Battle Details panel not identified"}
    if conflict:return {"role":None,"rows":[],"issue":"Visible side contradicts upload order"}
    raw=data.get("participants")
    rows=[]
    for x in raw[:25] if isinstance(raw,list) else []:
        if not isinstance(x,dict):continue
        player=short(x.get("player"))
        if not player:continue
        hero=short(x.get("first_hero"),40)
        hero=next((n for n in CATALOG if hero and n.casefold()==hero.casefold()),None)
        # Only an intact leftmost portrait of this participant is evidence.
        first_visible=x.get("first_portrait_visible") is True
        if not first_visible:hero=None
        level=integer(x.get("first_skill_level"),1,5) if hero and x.get("skill_level_explicit") is True else None
        active=x.get("first_skill_active") if x.get("active_marker_explicit") is True and type(x.get("first_skill_active")) is bool else None
        rows.append({"player":player,"hero":hero,"hero_level":integer(x.get("hero_level"),1,80) if first_visible else None,
                     "level":level,"active":active,"leader":x.get("leader_marker_explicit") is True})
    return {"role":role,"rows":rows,"issue":None if role else "Side not identified; upload in dedicated Joiner field"}

def collect(pages,role,leader_name=None):
    """Union overlapping scroll pages by participant, not by hero name."""
    seen={}; conflicts=set(); issues=[]
    for p in pages:
        if not p:continue
        if p.get("issue"):issues.append(p["issue"])
        if p.get("role")!=role:continue
        for r in p.get("rows",[]):
            key=name_key(r["player"])
            if r.get("leader") or (leader_name and key==name_key(leader_name)):continue
            if key not in seen:seen[key]=dict(r);continue
            old=seen[key]
            for field in ("hero","hero_level","level","active"):
                a,b=old.get(field),r.get(field)
                if (key,field) in conflicts:continue
                if a is not None and b is not None and a!=b:
                    conflicts.add((key,field));old[field]=None
                elif a is None:old[field]=b
    rows=list(seen.values())
    active=[r for r in rows if r["active"] is True and r["hero"] and r["level"]]
    # Do not promote arbitrary first four rows or maximum hero levels to active skills.
    confirmed=[{"name":r["hero"],"level":r["level"]} for r in active] if len(active)==4 and not conflicts and not issues and not any(r["active"] is True and (not r["hero"] or not r["level"]) for r in rows) else None
    return {"rows":rows,"active":confirmed,"conflicts":sorted(conflicts),"issues":list(dict.fromkeys(issues))}

def format_rows(info):
    lines=[]
    for r in info["rows"]:
        name=r["hero"]
        skill=CATALOG[name]["skills"][0]["name"] if name else "Unknown"
        state="active" if r["active"] is True else "inactive" if r["active"] is False else "activation unverified"
        lines.append(f"{r['player']}: {name or 'first portrait unknown'} | {skill} | skill Lv.{r['level'] or '?'} | {state}")
    if info["conflicts"]:lines.append("Conflicting participant readings: review overlapping pages.")
    if info["issues"]:lines.extend(info["issues"])
    if not info["active"]:lines.append("Four active first skills not verified. No automatic joiner selection or level assumption.")
    return lines
