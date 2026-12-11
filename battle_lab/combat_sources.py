"""Public game numeric reference catalog. Explicit refresh; no runtime HTTP.
Keep observed effect values separate from interpreted totals.
Sources: kingshotdata.com and ks-toolkit.com. No prose or artwork archived.
"""
import json,re,time
from pathlib import Path
from decimal import Decimal, InvalidOperation
from html import unescape
from urllib.request import Request,urlopen
from urllib.parse import urlsplit
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from .loadout_reference import Tables,get

DEST=Path(__file__).resolve().parent/"data"/"combat_sources.json"
SITE="https://kingshotdata.com"
PAGES={"academy":"/research/","war_basic":"/war-academy-research/",
       "war_advanced":"/advanced-truegold-research/","alliance":"/alliance-tech/"}
EXPECTED={"academy":191,"war_basic":30,"war_advanced":92,"alliance":60}

def fetch(path):
    with urlopen(Request(SITE+path,headers={"User-Agent":"KSintel reference audit"}),timeout=15) as r:
        if urlsplit(r.geturl()).hostname!="kingshotdata.com":raise ValueError("Unexpected redirect")
        raw=r.read(6_000_001)
    if len(raw)>6_000_000:raise ValueError("Oversized reference")
    return raw.decode("utf-8")

def plain(s):return " ".join(unescape(re.sub(r"<[^>]+>"," ",s)).split())
def decimal_value(s):
    m=re.fullmatch(r"\+?(\d+(?:\.\d+)?)\s*%",str(s).strip())
    return Decimal(m[1]) if m else None

def mode_and_totals(label,rows):
    # Determine cumulative/incremental only for explicit percentage ranges.
    m=re.search(r"\+?(\d+(?:\.\d+)?)%\s+to\s+\+?(\d+(?:\.\d+)?)%\s*$",label)
    values=[decimal_value(r["effect"]) for r in rows]
    if not rows or None in values or not m:return "unknown",None
    first,last=map(Decimal,m.groups())
    if values[0]!=first:return "unknown",None
    cumulative=values[-1]==last and all(a<=b for a,b in zip(values,values[1:]))
    increment=sum(values)==last
    if cumulative and increment and len(values)>1:return "ambiguous",None
    if cumulative:return "cumulative",list(map(float,values))
    if increment:
        total=Decimal(0);out=[]
        for v in values:total+=v;out.append(float(total))
        return "incremental",out
    return "conflict",None

def research_page(kind,html):
    out=[]
    for m in re.finditer(r'<details[^>]*class="ally-tech"[^>]*>(.*?)</details>',html,re.S):
        s=m[1]
        name=re.search(r"<strong>(.*?)</strong>",s,re.S)
        effect=re.search(r'class="ally-effect"[^>]*>(.*?)</span>',s,re.S)
        cap=re.search(r"Max Level\s+(\d+)",s)
        if not name or not effect:raise ValueError("Research schema changed")
        p=Tables();p.feed(s)
        tabs=[r for _,__,___,r in p.tables if r and "Effect" in r[0]]
        rows=[]
        if tabs:
            h=tabs[0][0];i=h.index("Effect")
            for row in tabs[0][1:]:
                if len(row)!=len(h) or not row[0].isdigit():raise ValueError("Bad research row")
                rows.append({"level":int(row[0]),"effect":row[i]})
        label=plain(effect[1]); title=plain(name[1])
        mode,totals=mode_and_totals(label,rows)
        if totals is not None:
            for r,v in zip(rows,totals):r["total_pct"]=v
        out.append({"name":title,"effect_label":label,"max_level":int(cap[1]) if cap else None,
                    "row_mode":mode,"levels":rows,"source":SITE+PAGES[kind]})
    if len({r["name"] for r in out})!=len(out):raise ValueError("Duplicate research names")
    return out

def retain_tables(path,kind):
    p=get(path+"/")
    selected={"masters":{"Expertise","Skills","Class milestones","Affinity levels","Research masteries","Research milestones"},
              "pets":{"Skill progression","Advancement milestones","Levels","Refinement grades"}}[kind]
    # Retain only factual labels, stat values, progress and skill unlock data.
    drop={"Manuscripts","Total manuscripts","Emblems","Total emblems","Pet Food","Total Pet Food",
          "Growth Manuals","Nutrient Potions","Promotion Medallions","Affinity from previous"}
    tables=[]
    for h,label,_,rows in p.tables:
        if h not in selected or len(rows)<2:continue
        cols=[i for i,x in enumerate(rows[0]) if x not in drop]
        if any(len(r)!=len(rows[0]) for r in rows[1:]):raise ValueError("Inconsistent table "+path)
        tables.append({"kind":h,"label":label,"columns":[rows[0][i] for i in cols],
                       "rows":[[r[i] for i in cols] for r in rows[1:]]})
    if not tables:raise ValueError("No numeric tables: "+path)
    return {"name":path.split("/")[-1],"source":"https://ks-toolkit.com"+path+"/",
            "tables":tables,"note":"Reference only; activation, stacking and refinement require evidence."}

def category_paths(category):
    root="/data/"+category+"/"
    return sorted({x.rstrip("/") for x in get(root).links if x.startswith(root)
                   and x.rstrip("/").split("/")[-1]!=category and x.rstrip("/")!=root.rstrip("/")})

def coverage(obj=None):
    obj=load() if obj is None else obj
    research=obj.get("research",{})
    allrows=[r for rows in research.values() for r in rows]
    return {"research":{k:len(v) for k,v in research.items()},"research_levels":sum(len(r["levels"]) for r in allrows),
            "research_missing_tables":[r["name"] for r in allrows if not r["levels"]],
            "research_unresolved_totals":sum(r["row_mode"] not in ("incremental","cumulative") for r in allrows),
            "masters":len(obj.get("masters",[])),"pets":len(obj.get("pets",[])),
            "master_tables":sum(len(x["tables"]) for x in obj.get("masters",[])),
            "pet_tables":sum(len(x["tables"]) for x in obj.get("pets",[]))}

@lru_cache(maxsize=1)
def load():
    try:return json.loads(DEST.read_text())
    except (OSError,ValueError):return {}

def refresh(dest=DEST):
    research={k:research_page(k,fetch(path)) for k,path in PAGES.items()}
    if {k:len(v) for k,v in research.items()}!=EXPECTED:raise ValueError("Incomplete research catalog")
    # The primary site omits Fortified Mail VI's level table.
    # Use the second site's explicit cumulative totals rather than interpolation.
    for row in research["academy"]:
        if row["name"]=="Fortified Mail VI" and not row["levels"]:
            path="/data/research/academy-fortified-mail-vi/"
            p=get(path)
            tab=next(r for h,_,__,r in p.tables if h=="Requirements and results" and r[0][-1]=="Total effect")
            levels=[]
            for x in tab[1:]:
                match=re.fullmatch(r"Cavalry Health \+(\d+(?:\.\d+)?)%",x[-1])
                if not match:raise ValueError("Unexpected fallback research effect")
                levels.append({"level":int(x[0]),"effect":"+"+match[1]+"%","total_pct":float(match[1])})
            if [x["level"] for x in levels]!=list(range(1,7)):raise ValueError("Incomplete fallback")
            row.update(levels=levels,row_mode="cumulative",max_level=6,source="https://ks-toolkit.com"+path)
    masters=category_paths("masters");pets=category_paths("pets")
    if len(masters)!=10 or len(pets)!=14:raise ValueError("Roster changed; review before refreshing")
    with ThreadPoolExecutor(max_workers=4) as pool:
        m=list(pool.map(lambda p:retain_tables(p,"masters"),masters))
        p=list(pool.map(lambda p:retain_tables(p,"pets"),pets))
    obj={"schema":1,"updated":int(time.time()),"research":research,"masters":m,"pets":p}
    dest=Path(dest);dest.parent.mkdir(parents=True,exist_ok=True)
    tmp=dest.with_suffix(".tmp");tmp.write_text(json.dumps(obj,ensure_ascii=False,separators=(",",":")));tmp.replace(dest)
    load.cache_clear()
    return coverage(obj)

def research_total(kind,name,level,obj=None):
    """Only a resolved percentage at a specified level; not a stat ledger.
    Missing data (including a missing level) is None, never a guessed zero.
    """
    if type(level) is not int or level<0:raise ValueError("Invalid level")
    obj=load() if obj is None else obj
    r=next((x for x in obj.get("research",{}).get(kind,[]) if x["name"].casefold()==name.casefold()),None)
    if r is None:return None
    if level==0:return 0.
    if r["row_mode"] in ("cumulative","incremental"):
        return next((x.get("total_pct") for x in r["levels"] if x["level"]==level),None)
    # Explicitly documented maximum endpoint can be resolved even if an intermediate cell is blank.
    if kind=="alliance" and level==r.get("max_level"):
        endpoint=re.search(r"\bto\s+\+?(\d+(?:\.\d+)?)%\s*$",r["effect_label"])
        cell=next((decimal_value(x["effect"]) for x in r["levels"] if x["level"]==level),None)
        if endpoint and cell is not None and cell==Decimal(endpoint[1]):return float(cell)
    _,values=mode_and_totals(r["effect_label"],r["levels"])
    return next((v for x,v in zip(r["levels"],values) if x["level"]==level),None) if values is not None else None

def search_reference(query):
    """Compact reference candidates for the AI's retrieval path. No player inference."""
    query=" ".join(query.casefold().replace("-"," ").split())
    obj=load(); matches=[]
    for group in ("masters","pets"):
        for row in obj.get(group,[]):
            label=row["name"].replace("-"," ")
            if re.search(r"(?<!\w)"+re.escape(label)+r"(?!\w)",query):
                summaries=[{"table":t["label"],"columns":t["columns"],"first":t["rows"][0],"last":t["rows"][-1]} for t in row["tables"] if t["rows"]]
                matches.append(("Numeric reference: "+row["source"],json.dumps(summaries,ensure_ascii=False)))
    for group,rows in obj.get("research",{}).items():
        for row in rows:
            if re.search(r"(?<!\w)"+re.escape(row["name"].casefold())+r"(?!\w)",query):
                matches.append(("Research "+group+" / "+row["source"],json.dumps(row,ensure_ascii=False)))
    return matches

if __name__=="__main__":
    import sys
    print(json.dumps(refresh() if sys.argv[1:]==["--refresh"] else coverage(),ensure_ascii=False))
