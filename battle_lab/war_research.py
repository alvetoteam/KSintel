"""Research stat/capacity ledger from the persisted numeric snapshot.
Only confirmed player research levels are used; unlisted nodes are unknown.
For replay, all visible stats remain unchanged. No capacity inflation.
"""
import re
from decimal import Decimal
from .combat_sources import load,research_total
TYPES=("infantry","cavalry","archer")
STATS=("attack","defense","health","lethality")
GROUPS=("academy","war_basic","war_advanced","alliance")
def zero():return {t:dict.fromkeys(STATS,0.) for t in TYPES}
def numeric(s):
    m=re.fullmatch(r"\+?([\d,]+(?:\.\d+)?)([KkMm]?)",str(s).strip())
    if not m:return None
    return Decimal(m[1].replace(",",""))*({"":1,"k":1000,"m":1000000}[m[2].lower()])
def capacity_values(row):
    m=re.search(r"(\+?[\d,.]+[KkMm]?)\s+to\s+(\+?[\d,.]+[KkMm]?)$",row["effect_label"])
    vals=[numeric(x["effect"]) for x in row["levels"]]
    if not m or not vals or None in vals:return None
    first,last=map(numeric,m.groups())
    if vals[0]!=first:return None
    cumulative=vals[-1]==last and all(a<=b for a,b in zip(vals,vals[1:]))
    incremental=sum(vals)==last
    if cumulative:return [int(v) for v in vals]
    if incremental:
        out=[];n=0
        for v in vals:n+=v;out.append(int(n))
        return out
    return None
def stat_scope(label):
    m=re.match(r"(Infantry|Cavalry|Archer|Squads?'?|Troops?'?)\s+(Attack|Defense|Defence|Health|Lethality)\s+\+",label,re.I)
    if not m:return None
    t,s=m[1].lower(),m[2].lower().replace("defence","defense")
    return ((t,) if t in TYPES else TYPES),s
def relevant(row):
    if stat_scope(row["effect_label"]):return "stat"
    if re.search(r"(rally|deployment|deploy) (?:squad )?cap",row["effect_label"],re.I):return "capacity"
    return None
def audit(levels,groups=GROUPS,reference=None):
    obj=load() if reference is None else reference
    if not isinstance(levels,dict) or set(groups)-set(GROUPS) or set(levels)-set(groups):raise ValueError("Invalid research groups")
    stats=zero();cap={"rally":0,"deployment":0};missing=[];accepted=[]
    for group in groups:
        rows=obj.get("research",{}).get(group)
        if not rows:raise ValueError("Research reference unavailable: "+group)
        # Operator policy for the studied alliances: Alliance Tech is always maxed.
        supplied=levels.get(group,{r["name"]:r["max_level"] for r in rows} if group=="alliance" else {})
        if not isinstance(supplied,dict) or set(supplied)-{r["name"] for r in rows}:raise ValueError("Unknown research node")
        for row in rows:
            name=row["name"];kind=relevant(row)
            if kind is None:continue
            level=supplied.get(name)
            if type(level) is not int or level<0 or (level and level not in {r["level"] for r in row["levels"]}):
                missing.append(group+":"+name);continue
            if kind=="stat":
                value=research_total(group,name,level,obj)
                if value is None:missing.append(group+":"+name);continue
                types,stat=stat_scope(row["effect_label"])
                for t in types:stats[t][stat]+=value
            else:
                values=capacity_values(row)
                value=0 if level==0 else next((v for r,v in zip(row["levels"],values or []) if r["level"]==level),None)
                if value is None:missing.append(group+":"+name);continue
                cap["rally" if "rally" in row["effect_label"].casefold() else "deployment"]+=value
            accepted.append({"group":group,"name":name,"level":level,"value":value,"kind":kind})
    return {"stats":stats,"capacity":cap,"accepted":accepted,"missing":missing,"complete":not missing,"note":"Additive research contribution only. Do not reapply to observed Stat Bonuses. Maximum levels are not actual player levels."}
def maximum(group,reference=None):
    obj=load() if reference is None else reference
    rows=obj["research"][group]
    return audit({group:{r["name"]:r["levels"][-1]["level"] for r in rows if r["levels"]}},(group,),obj)
def alliance_reference(reference=None):
    r=audit({},("alliance",),reference)
    return {**r,"status":"operator_assumed_max_for_both_sides","applies_to":["attacker","defender"],"included_in_report_stats":True}
def search_reference(query):
    import json
    q=query.casefold()
    if not any(s in q for s in ("war academy","advanced truegold","war research","research","alliance","allaince","اكاديمي","أكاديمي","تحالف")):return []
    docs=[]
    if load().get("research",{}).get("alliance"):
        r=alliance_reference()
        docs.append(("Alliance Tech policy (operator assumption, both sides)",json.dumps({"stats":r["stats"],"missing":r["missing"],"included_in_report_stats":True},separators=(",",":"))))
    for g in ("war_basic","war_advanced"):
        if not load().get("research",{}).get(g):continue
        r=maximum(g)
        docs.append(("War Academy "+g+" maximum reference (NOT actual player)",json.dumps({"stats":r["stats"],"capacity":r["capacity"],"unresolved":r["missing"]},separators=(",",":"))))
    return docs
