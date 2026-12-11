"""Combat-only source reference. Explicit refresh; no runtime web calls.
Numeric facts and short labels only. Scope is reviewed separately from magnitude.
"""
import json,re
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from .combat_sources import fetch,plain
from .loadout_reference import Tables
from .hero_model import CATALOG
DEST=Path(__file__).resolve().parent/"data"/"combat_properties.json"
SITE="https://kingshotdata.com"
# Talent = slot 0. Skill numbers retain original UI order.
MASTER_RULES={
 "cassia":{0:("all",["deployment_capacity"]),2:("all",["attack","defense"]),3:("all",["lethality","health"]),4:("all",["rally_capacity"])},
 "guinevere":{0:("swordland",["attack","defense"]),3:("swordland",["lethality","health"]),4:("swordland",["rally_capacity"])},
 "olander":{0:("kvk_battle",["attack","defense"]),3:("kvk_battle",["lethality","health"]),4:("kvk_battle",["rally_capacity"])},
 "valora":{0:("bear",["bear_points"]),1:("bear",["rally_capacity"]),4:("bear",["deployment_capacity"])},
 "aena":{0:("caravan_raid",["attack","defense"])},
 "isnor":{0:("eternity",["lethality","health"]),2:("eternity",["deployment_capacity"])},
 "pan":{},"roman":{},"wilson":{},"catherine":{}
}
def tables(html):
    p=Tables();p.feed(html);return [r for h,l,g,r in p.tables if len(r)>1]
def cards(html):
    out=[]
    for c in re.split(r'<div class="skill-card(?: skill-card-with-levels)?">',html)[1:]:
        name=re.search(r'class="skill-name"[^>]*>(.*?)</strong>',c,re.S)
        badge=re.search(r'class="badge"[^>]*>(.*?)</span>',c,re.S)
        if not name:continue
        vals=[]
        for k,v in re.findall(r'class="skill-vals-label"[^>]*>(.*?)</span>.*?class="skill-vals-display[^"]*"[^>]*>(.*?)</span>',c,re.S):
            label=plain(k).rstrip(":");raw=plain(v).split(" / ")
            if label=="Unlock":continue
            if all(re.fullmatch(r"[+-]?\d[\d,]*(?:\.\d+)?%?",x.strip()) for x in raw):
                vals.append({"label":label,"values":[float(x.strip().replace(",","").rstrip("%")) for x in raw],"unit":"percent" if raw[0].strip().endswith("%") else "number"})
        out.append({"name":plain(name[1]),"badge":plain(badge[1]) if badge else None,"values":vals})
    return out
def master(name):
    path="/masters/"+name+"/";html=fetch(path)
    ts=tables(html);aff=next(r for r in ts if r[0]==["Level","Affinity","Advancement","Stats"])
    affinity={int(r[0]):r[3] for r in aff[1:]}
    if set(affinity)!=set(range(101)):raise ValueError("Incomplete affinity "+name)
    source_cards=cards(html)
    if len(source_cards)!=5:raise ValueError("Unexpected Master cards "+name)
    skills=[]
    for slot,(scope,keys) in MASTER_RULES[name].items():
        card=source_cards[slot]
        if len(card["values"])<len(keys):raise ValueError("Missing skill values "+name)
        # Match number of retained columns and deliberately discard unrelated secondary benefits.
        vals=card["values"][:len(keys)]
        skills.append({"slot":slot,"name":card["name"],"scope":scope,
                       "effects":{k:v["values"] for k,v in zip(keys,vals)}})
    paths=[];milestones=[]
    for tab in ts:
        h=tab[0]
        if "Progress buff (path)" in h:
            for row in tab[1:]:
                paths.append({"path":row[h.index("Path")],"levels":row[h.index("Levels")],"progress":row[h.index("Progress buff (path)")]})
        if "Path Stats buff" in h:
            for row in tab[1:]:
                milestones.append({"level":int(row[h.index("Research Lv")]),"stat":row[h.index("Path Stats buff")],"amount":row[h.index("Amount")]})
    return {"name":name,"source":SITE+path,"affinity":affinity,"skills":skills,"research_paths":paths,"research_milestones":milestones}
def hero(item):
    name,h=item;url=h["source"];path=url.split(SITE)[-1].split("#")[0]
    html=fetch(path)
    sec=re.search(r'id="expedition-skills"[^>]*>(.*?)</section>',html,re.S)
    if not sec:raise ValueError("No Expedition "+name)
    skills=cards(sec[1])
    # The primary page has a typographical error; retain the original label.
    if name=="Hilde":
        for skill in skills:
            if skill["name"]=="Elixir oftrength":
                skill["source_name"]=skill["name"]
                skill["name"]="Elixir of Strength"
    # Marlin's third Expedition skill is absent on the primary page.
    if name=="Marlin" and not any(x["name"]=="Dynamo" for x in skills):
        from .loadout_reference import get
        p=get("/data/heroes/marlin/")
        row=next(r for h,l,g,t in p.tables if h=="Abilities" and "Expedition" in l for r in t if r[0]=="Dynamo")
        values=[float(v.rstrip("%")) for v in row[2:]]
        if len(values)!=5:raise ValueError("Incomplete Dynamo levels")
        skills.append({"name":"Dynamo","badge":"Expedition","values":[{"label":"Damage Dealt Up","values":values,"unit":"percent"}],
                       "source":"https://ks-toolkit.com/data/heroes/marlin/","trigger":{"chance_pct":50}})
    if name=="Sophia":
        for skill in skills:
            if skill["name"]=="Arcane Pact":skill["trigger"]={"every_turn":True,"damage_taken_reduction_pct":50}
            elif skill["name"]=="Terror - Deathblow":skill["trigger"]={"period_turns":2,"duration_turns":1,"effect_turn":"following","affected_attack_class":"cavalry","status":"terror","probability":None}
            elif skill["name"]=="Terror - Annihilation":skill["trigger"]={"requires_status":"terror","affected_attack_class":"all"}
    w=re.search(r'id="exclusive-weapon"[^>]*>(.*?)</section>',html,re.S)
    widgets=[c for c in cards(w[1]) if c["badge"]=="Exclusive Expedition"] if w else []
    expected=[s["name"] for s in h["skills"]]
    return {"name":name,"source":url,"skills":skills,"widget":widgets,
            "order_matches":expected==[s["name"] for s in skills],
            "model_order":expected,"missing_model_names":[n for n in expected if n not in [s["name"] for s in skills]]}
def refresh(dest=DEST):
    with ThreadPoolExecutor(max_workers=4) as p:
        heroes=list(p.map(hero,CATALOG.items()))
        masters=list(p.map(master,MASTER_RULES))
    if len(heroes)!=40 or sum(len(h["skills"]) for h in heroes)!=108 or sum(len(h["widget"]) for h in heroes)!=28 or any(not h["order_matches"] for h in heroes):
        raise ValueError("Expedition roster or order changed; review before replacing reference")
    obj={"heroes":heroes,"masters":masters}
    dest=Path(dest);dest.parent.mkdir(parents=True,exist_ok=True)
    temp=dest.with_suffix(".tmp");temp.write_text(json.dumps(obj,ensure_ascii=False,separators=(",",":")));temp.replace(dest);load.cache_clear()
    return coverage(obj)
@lru_cache(maxsize=1)
def load():
    try:return json.loads(DEST.read_text())
    except (OSError,ValueError):return {}
def coverage(obj=None):
    obj=load() if obj is None else obj
    hs=obj.get("heroes",[]);ms=obj.get("masters",[])
    return {"heroes":len(hs),"primary_skills":sum(len(h["skills"]) for h in hs),"widget_skills":sum(len(h["widget"]) for h in hs),"order_discrepancies":[(h["name"],h["missing_model_names"]) for h in hs if not h["order_matches"]],"masters":len(ms),"scoped_master_skills":sum(len(m["skills"]) for m in ms),"affinity_rows":sum(len(m["affinity"]) for m in ms),"research_milestones":sum(len(m["research_milestones"]) for m in ms)}
def master_effects(name,affinity,talent,skills,event,reference=None):
    """Return source-backed passive/conditional effects separately from observed totals.
    No extra troops added to original report counts. Research progress separately required.
    """
    if event not in ("normal","kvk_battle","swordland","bear","caravan_raid","eternity"):raise ValueError("Explicit event required")
    ref=load() if reference is None else reference
    m=next((m for m in ref.get("masters",[]) if m["name"]==name.casefold()),None)
    if not m:raise ValueError("Unknown Master")
    if type(affinity) is not int or not 0<=affinity<=100:raise ValueError("Unknown affinity")
    raw=m["affinity"].get(str(affinity),m["affinity"].get(affinity))
    if raw is None:raise ValueError("Missing affinity row")
    out={"affinity_stats":raw,"effects":[],"missing":[]}
    for s in m["skills"]:
        if s["scope"] not in ("all",event):continue
        slot=s["slot"];level=talent if slot==0 else skills.get(slot)
        if type(level) is not int or level<0 or any(level>len(v) for v in s["effects"].values()):
            out["missing"].append(s["name"]);continue
        out["effects"].extend({"source":s["name"],"stat":k,"value":v[level-1] if level else 0,"scope":s["scope"]} for k,v in s["effects"].items())
    if affinity==100:out["missing"].append("Special Research progress and unlocked milestones")
    return out
def search_reference(query):
    q=query.casefold();obj=load();out=[]
    for h in obj.get("heroes",[]):
        if re.search(r"(?<!\w)"+re.escape(h["name"].casefold())+r"(?!\w)",q):
            for n,skill in enumerate(h["skills"],1):
                out.append(("Expedition "+h["name"]+" #"+str(n),json.dumps({"name":skill["name"],"values":skill["values"],"trigger":skill.get("trigger"),"source":skill.get("source",h["source"])},ensure_ascii=False)))
            if h["widget"]:
                out.append(("Exclusive Expedition "+h["name"],json.dumps(h["widget"],ensure_ascii=False)))
    for m in obj.get("masters",[]):
        if re.search(r"\b"+re.escape(m["name"])+r"\b",q):
            # Compact event-scope facts; actual values fetched by master_effects.
            out.append(("Master affinity cap "+m["name"]+" / "+m["source"],m["affinity"].get("100","unknown")))
            for skill in m["skills"]:
                out.append(("Master "+m["name"]+" / "+m["source"],json.dumps(skill,ensure_ascii=False)))
    return out
if __name__=="__main__":
    import sys
    print(json.dumps(refresh() if sys.argv[1:]==["--refresh"] else coverage(),ensure_ascii=False))
