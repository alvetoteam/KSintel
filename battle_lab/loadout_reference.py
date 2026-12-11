"""On-demand numeric reference import. No network access in battle runtime.
Source: https://ks-toolkit.com/data/heroes/ and /data/gear/.
Facts/skill names only; no story, descriptions or artwork copied.
Do not equate catalog coverage with validated PvP effects.
"""
import json,re,time
from pathlib import Path
from html.parser import HTMLParser
from urllib.request import urlopen,Request
from urllib.parse import urlsplit
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from functools import lru_cache

ROOT=Path(__file__).parent/"data"
DEST=Path(__file__).resolve().parent/"data"/"loadout_reference.json"
BASE="https://ks-toolkit.com"
SLOTS={"helmet":"head","armor":"chest","gloves":"hands","boots":"feet"}
TYPES=("infantry","cavalry","archer")
COLORS=("gray","green","blue","purple","gold")
class Tables(HTMLParser):
    def __init__(self):
        super().__init__();self.heading="";self.tag=None;self.buf=[];self.row=None;self.cell=None;self.table=None;self.tables=[];self.links=[];self.region="";self.group=None;self.tabs={}
    def handle_starttag(self,t,attrs):
        a=dict(attrs)
        if t=="a": self.links.append(a.get("href",""))
        if t in ("h2","h3"): self.tag=t;self.buf=[]
        if t=="div" and a.get("data-wiki-table-scroll") is not None or t=="div" and "wiki-table-scroll" in a.get("class","").split():
            self.region=a.get("aria-label","")
        if t=="div" and a.get("role")=="tabpanel":
            m=re.search(r"-group-(\d+)-panel-(\d+)$",a.get("id",""))
            if m:self.group=tuple(map(int,m.groups()))
        if t=="table": self.table=[]
        if t=="tr" and self.table is not None:self.row=[]
        if t in ("td","th") and self.row is not None:self.cell=[]
    def handle_endtag(self,t):
        if t==self.tag:self.heading=" ".join(" ".join(self.buf).split());self.tag=None
        if t in ("td","th") and self.cell is not None:self.row.append(" ".join(" ".join(self.cell).split()));self.cell=None
        if t=="tr" and self.row is not None:self.table.append(self.row);self.row=None
        if t=="table" and self.table is not None:
            self.tables.append((self.heading,self.region,self.group,self.table));self.table=None
    def handle_data(self,d):
        if self.tag:self.buf.append(d)
        if self.cell is not None:self.cell.append(d)

def get(path):
    url=BASE+path
    with urlopen(Request(url,headers={"User-Agent":"KSintel numeric reference audit"}),timeout=12) as r:
        if urlsplit(r.geturl()).hostname!="ks-toolkit.com":raise ValueError("Unexpected redirect")
        data=r.read(6_000_001)
    if len(data)>6_000_000:raise ValueError("Oversized source")
    p=Tables();p.feed(data.decode("utf-8"));return p

def number(s):
    s=s.strip().replace(",","").replace("%","").replace("+","")
    if not re.fullmatch(r"-?\d+(?:\.\d+)?",s):raise ValueError("Not numeric")
    return float(s) if "." in s else int(s)

def skill_rows(rows):
    # Titles and numeric cells only. Semantics must be reviewed separately.
    out=[]
    for r in rows[1:]:
        if len(r)!=7:raise ValueError("Unexpected skill table")
        values=r[2:]
        if any(len(x)>100 for x in values):raise ValueError("Unexpected value")
        out.append({"name":r[0],"levels":values})
    return out

def hero_page(hero,path):
    p=get(path);tables=[(h,r) for h,_,__,r in p.tables if r]
    abilities=[r for h,r in tables if h=="Abilities" and r[0][:2]==["Ability","What it does"]]
    widgets=[r for h,r in tables if h=="Exclusive Gear abilities" and r[0][:2]==["Ability","What it does"]]
    if len(abilities)!=2:raise ValueError("Missing ability mode")
    stats=next(r for h,r in tables if h=="Maximum stats" and r[0]==["Stars","Attack","Defence"])
    stars={str(i):{"attack":number(r[1]),"defense":number(r[2])} for i,r in enumerate(stats[1:])}
    if set(stars)!=set(map(str,range(6))):raise ValueError("Incomplete star data")
    result={"name":hero["name"],"type":hero["type"],"rarity":hero["rarity"],"generation":hero["generation"],"source":BASE+path,"stars":stars,
            "conquest":skill_rows(abilities[0]),"expedition":skill_rows(abilities[1]),"widget":None}
    if hero["rarity"]=="mythic":
        if len(widgets)!=2:raise ValueError("Missing widget abilities")
        power=next(r for h,r in tables if h=="Exclusive Gear levels" and r[0]==["Lv.","Widgets","Total widgets","Power"])
        stats=next(r for h,r in tables if h=="Exclusive Gear levels" and r[0][-1]=="Expedition skill")
        pw={int(r[0]):number(r[3]) for r in power[1:]}
        levels={str(int(r[0])):{"health":number(r[2]),"lethality":number(r[1]),"power":pw[int(r[0])],"skill_level":int(r[0])//2} for r in stats[1:]}
        if set(levels)!=set(map(str,range(1,11))):raise ValueError("Incomplete widget data")
        result["widget"]={"levels":levels,"conquest":skill_rows(widgets[0]),"expedition":skill_rows(widgets[1])}
    return result

def gear_page(slot,slug):
    p=get("/data/gear/hero-gear-"+slug+"/")
    out={}
    for _,label,group,rows in p.tables:
        if not group or not rows or rows[0][:2]!=["Level","Power"]:continue
        i,j=group
        if not 0<=i<3 or not 0<=j<5:raise ValueError("Unknown gear group")
        expected=("Common","Uncommon","Rare","Epic","Mythic / Red")[j]
        if not label.endswith("("+expected+")"):raise ValueError("Gear rarity label mismatch")
        stat="lethality" if slot in ("helmet","boots") else "health"
        index=rows[0].index("Expedition Lethality" if stat=="lethality" else "Expedition Troop Health")
        key=":".join((TYPES[i],slot,COLORS[j]))
        levels={str(int(r[0])):{"base_power":number(r[1]),stat:number(r[index])} for r in rows[1:]}
        if set(levels)!=set(map(str,range((j+1)*20+1))):raise ValueError("Gear level gap")
        if key in out:raise ValueError("Duplicate table")
        out[key]={"label":label,"levels":levels,"source":BASE+"/data/gear/hero-gear-"+slug+"/"}
    if len(out)!=15:raise ValueError("Incomplete gear slot")
    return out

def refresh(dest=DEST):
    roster=json.loads((ROOT/"hero_roster_reference.json").read_text())["heroes"]
    links=set(get("/data/heroes/").links)
    jobs=[]
    for h in roster:
        path="/data/heroes/"+h["name"].lower().replace(" & ","-and-").replace(" ","-")
        if path not in links and path+"/" not in links:raise ValueError("Missing page: "+h["name"])
        jobs.append((h,path+"/"))
    with ThreadPoolExecutor(max_workers=4) as pool:
        heroes=list(pool.map(lambda x:hero_page(*x),jobs))
        gear={}
        for result in pool.map(lambda x:gear_page(*x),SLOTS.items()):gear.update(result)
    obj={"updated":int(time.time()),"source":"KingShot Toolkit community tables; numeric reference, not engine verification","heroes":{h["name"]:h for h in heroes},"gear":gear}
    dest=Path(dest);dest.parent.mkdir(parents=True,exist_ok=True)
    tmp=dest.with_suffix(".tmp");tmp.write_text(json.dumps(obj,ensure_ascii=False,separators=(",",":")));tmp.replace(dest)
    load.cache_clear()
    return coverage(obj)

@lru_cache(maxsize=1)
def load():
    try:return json.loads(DEST.read_text())
    except (OSError,ValueError):return {"heroes":{},"gear":{}}

def coverage(obj=None):
    obj=load() if obj is None else obj
    return {"heroes":len(obj["heroes"]),"expedition_skills":sum(len(h["expedition"]) for h in obj["heroes"].values()),"widget_heroes":sum(h["widget"] is not None for h in obj["heroes"].values()),"widget_levels":sum(len(h["widget"]["levels"]) for h in obj["heroes"].values() if h["widget"]),"gear_tables":len(obj["gear"]),"gear_level_rows":sum(len(g["levels"]) for g in obj["gear"].values())}

def absolute_level(color,displayed):
    if type(displayed) is not int or displayed<0:return None
    if color=="red":
        return 100+displayed if 1<=displayed<=100 else displayed if 101<=displayed<=200 else None
    caps={"gray":20,"grey":20,"green":40,"blue":60,"purple":80,"gold":100}
    return displayed if color in caps and displayed<=caps[color] else None

def equipment_stats(hero_type,slot,color,displayed,mastery,obj=None):
    from .gear_math import hero_primary_bonus,imbuement_bonus
    obj=load() if obj is None else obj
    level=absolute_level(color,displayed)
    if level is None or slot not in SLOTS or hero_type not in TYPES:return None
    stat="lethality" if slot in ("helmet","boots") else "health"
    color="gray" if color=="grey" else color
    row=obj["gear"].get(":".join((hero_type,slot,color)),{}).get("levels",{}).get(str(level))
    if color=="red":
        req=min(15,10+displayed//20) if displayed<=100 else min(15,10+(level-100)//20)
        if type(mastery) is not int or not req<=mastery<=20:return None
        primary=hero_primary_bonus("red",level-100,mastery)
        stage=(level-100)//20*20
        return {"absolute_level":level,"stats":{stat:float(primary),**{k:float(v) for k,v in imbuement_bonus(slot,stage).items()}},"power":None,"status":"estimated red stats; red power unavailable"}
    if not row and color in ("purple","gold"):
        # Offline high-rarity primary bonus fallback, independently sourced.
        from .equipment_reference import HERO_GEAR
        ref=HERO_GEAR.get((color,level))
        if ref:
            primary=hero_primary_bonus(color,level,mastery)
            if primary is not None:
                return {"absolute_level":level,"stats":{stat:float(primary)},"power":None,"status":"offline community formula; power unknown"}
    if not row:return None
    if color=="gold":
        if type(mastery) is not int or not 0<=mastery<=20:return None
    elif mastery not in (None,0):return None
    factor=1+(mastery or 0)/10
    return {"absolute_level":level,"stats":{stat:row[stat]*factor},"power":row["base_power"] if not mastery else None,
            "base_power":row["base_power"],"status":"source base stats; mastery factor" if mastery else "source base stats"}

def hero_profile(name,stars,widget,gear,obj=None):
    obj=load() if obj is None else obj
    h=obj["heroes"].get(name)
    if not h and obj is load():
        from .equipment_reference import HEROES
        h=HEROES.get(name)
    if not h or type(stars) is not int or str(stars) not in h["stars"]:return None
    stats={k:float(h["stars"][str(stars)].get(k,0)) for k in ("attack","defense","health","lethality")}
    missing=[]; pieces={}; w=None
    if h["widget"] is not None:
        if widget==0:w={"power":0,"health":0,"lethality":0,"skill_level":0}
        else:w=h["widget"]["levels"].get(str(widget))
        if w is None:missing.append("widget")
        else:
            for k in ("health","lethality"):stats[k]+=w[k]
    for slot in SLOTS:
        g=gear.get(slot)
        v=equipment_stats(h["type"],slot,*g,obj=obj) if isinstance(g,list) and len(g)==3 else None
        pieces[slot]=v
        if v is None:missing.append(slot)
        else:
            for k,val in v["stats"].items():stats[k]+=val
    return {"name":name,"type":h["type"],"troop_stats":stats,"pieces":pieces,"widget":w,"missing":missing,
            "complete":not missing,"power_complete":False,
            "note":"Troop-stat contribution, not full Hero Power or battle damage. Never add to observed Stat Bonuses again."}

def gear_upgrade_delta(original,replacement,obj=None):
    """Only a confirmed gear-only change; never alter skills or widgets here."""
    if any(original.get(k)!=replacement.get(k) for k in ("name","stars","widget")):
        raise ValueError("Gear-only change requires identical hero, stars and widget")
    def build(d):
        return hero_profile(d["name"],d["stars"],d["widget"],d["gear"],obj)
    before,after=build(original),build(replacement)
    if not before or not after or not before["complete"] or not after["complete"]:
        raise ValueError("Both gear loadouts must be complete")
    return before["type"],{k:after["troop_stats"][k]-before["troop_stats"][k] for k in before["troop_stats"]}

if __name__=="__main__":
    import sys
    print(json.dumps(refresh() if sys.argv[1:]==["--refresh"] else coverage()))
