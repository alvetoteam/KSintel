"""Guild-scoped, bounded learning data. No raw battle screenshots or secrets."""
import hashlib
import io
import json
import os
import re
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from PIL import Image,ImageOps

ROOT=Path(__file__).parent/"data"
DB=Path("data/ai_lab.sqlite")
MAX_NOTES=200
MAX_BATTLES=100
MAX_PORTRAITS=160

@contextmanager
def database(path=None):
    path=Path(path or DB)
    path.parent.mkdir(parents=True,exist_ok=True)
    conn=sqlite3.connect(path,timeout=5)
    try:
        os.chmod(path,0o600)
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS notes(guild TEXT, topic TEXT, fact TEXT, source TEXT, updated INTEGER, PRIMARY KEY(guild,topic));
        CREATE TABLE IF NOT EXISTS battles(guild TEXT, digest TEXT, summary TEXT, updated INTEGER, PRIMARY KEY(guild,digest));
        CREATE TABLE IF NOT EXISTS evaluations(guild TEXT, digest TEXT, actual TEXT, predicted TEXT, updated INTEGER, PRIMARY KEY(guild,digest));
        CREATE TABLE IF NOT EXISTS usage(guild TEXT, day TEXT, calls INTEGER, input INTEGER, output INTEGER, PRIMARY KEY(guild,day));
        CREATE TABLE IF NOT EXISTS portraits(guild TEXT, name TEXT, digest TEXT, image BLOB, updated INTEGER, PRIMARY KEY(guild,digest));
        """)
        yield conn
        conn.commit()
    finally:
        conn.close()

def clean(s,n):
    return " ".join(str(s).split())[:n]

def add_note(guild,topic,fact,source,path=None):
    topic,fact,source=clean(topic,100),clean(fact,700),clean(source,200)
    if not all((topic,fact,source)): raise ValueError("Topic, fact and source required.")
    with database(path) as db:
        if db.execute("SELECT count(*) FROM notes WHERE guild=?",(str(guild),)).fetchone()[0]>=MAX_NOTES and not db.execute("SELECT 1 FROM notes WHERE guild=? AND topic=?",(str(guild),topic.casefold())).fetchone():
            raise ValueError("Knowledge limit reached.")
        db.execute("INSERT OR REPLACE INTO notes VALUES(?,?,?,?,?)",(str(guild),topic.casefold(),fact,source,int(time.time())))

def save_battle(guild,summary,path=None):
    summary=str(summary)[:12000]
    digest=hashlib.sha256(summary.encode()).hexdigest()
    with database(path) as db:
        db.execute("INSERT OR REPLACE INTO battles VALUES(?,?,?,?)",(str(guild),digest,summary,int(time.time())))
        db.execute("DELETE FROM battles WHERE guild=? AND digest NOT IN (SELECT digest FROM battles WHERE guild=? ORDER BY updated DESC,rowid DESC LIMIT ?)",(str(guild),str(guild),MAX_BATTLES))

def recent_battles(guild,path=None):
    with database(path) as db:
        return db.execute("SELECT digest,summary,updated FROM battles WHERE guild=? ORDER BY updated DESC,rowid DESC LIMIT 5",(str(guild),)).fetchall()

def record_usage(guild,inputs,outputs,calls=1,path=None):
    with database(path) as db:
        db.execute("INSERT INTO usage VALUES(?,?,?,?,?) ON CONFLICT(guild,day) DO UPDATE SET calls=calls+excluded.calls,input=input+excluded.input,output=output+excluded.output",(str(guild),time.strftime("%Y-%m-%d",time.gmtime()),int(calls),int(inputs),int(outputs)))
        db.execute("DELETE FROM usage WHERE day<date('now','-90 days')")

def stats(guild,path=None):
    g=str(guild)
    with database(path) as db:
        counts=[db.execute("SELECT count(*) FROM "+t+" WHERE guild=?",(g,)).fetchone()[0] for t in ("notes","portraits","battles")]
        usage=db.execute("SELECT coalesce(sum(calls),0),coalesce(sum(input),0),coalesce(sum(output),0) FROM usage WHERE guild=? AND day=date('now')",(g,)).fetchone()
    return (*counts,*usage)

def catalog():
    return json.loads((ROOT/"hero_roster_reference.json").read_text())["heroes"]

def terms(s):
    return set(re.findall(r"[\w]+",s.casefold()))

def knowledge(guild,query,limit=3500,path=None):
    q=terms(query)
    rules=json.loads((ROOT/"combat_rules_reference.json").read_text())
    docs=[("Combat rules (repository reference)",json.dumps(rules["official"],ensure_ascii=False)),
          ("Model limitations",json.dumps(rules["warnings"],ensure_ascii=False))]
    from .war_research import search_reference as war_reference
    docs.extend(war_reference(query))
    from .battle_effects import search_reference as battle_effects
    docs.extend(battle_effects(query))
    from .master_combat import search_reference as master_reference
    docs.extend(master_reference(query))
    from .equipment_reference import search_reference as equipment_reference
    docs.extend(equipment_reference(query))
    from .troop_progression import search_reference as troop_progression
    docs.extend(troop_progression(query))
    from .loadout_reference import load
    for hero in load()["heroes"].values():
        if q & terms(hero["name"]):
            facts={"name":hero["name"],"stars":hero["stars"],"expedition":hero["expedition"],"widget_expedition":hero["widget"]["expedition"] if hero["widget"] else []}
            docs.append(("Community numeric reference: "+hero["source"],json.dumps(facts,ensure_ascii=False)))
    for name in ("hero_roster_reference.json","leader_skills_reference.json","joiner_skills_reference.json","troop_skills_reference.json"):
        obj=json.loads((ROOT/name).read_text())
        for row in obj.get("heroes",obj.get("rows",[])):
            label=str(row.get("name",row.get("type","")))
            if label and (q & terms(label)):
                docs.append((name+" / "+label,json.dumps(row,ensure_ascii=False)))
    from .combat_sources import search_reference
    from .combat_properties import search_reference as combat_properties
    docs.extend(combat_properties(query))
    docs.extend(search_reference(query))
    with database(path) as db:
        notes=db.execute("SELECT topic,fact,source FROM notes WHERE guild=? ORDER BY updated DESC",(str(guild),)).fetchall()
    ranked=sorted(notes,key=lambda x:len(q & terms(x[0]+" "+x[1])),reverse=True)
    # Preserve scoped corrections even when a larger reference catalog fills the context.
    relevant=[("Admin note (not independently verified): "+topic+"; source "+source,fact)
              for topic,fact,source in ranked if q & terms(topic+" "+fact)]
    docs=docs[:2]+relevant+docs[2:]
    lines=[]; used=0
    for label,body in docs:
        line=label+": "+body
        if len(line)>limit-used: continue
        lines.append(line); used+=len(line)+1
    return "\n".join(lines)

def portrait(payload):
    if len(payload)>2*1024*1024: raise ValueError("Portrait max 2 MiB.")
    with Image.open(io.BytesIO(payload)) as im:
        if im.format not in ("PNG","JPEG","WEBP") or im.width*im.height>4_000_000 or min(im.size)<24:
            raise ValueError("Use a cropped PNG/JPEG/WebP portrait.")
        im=ImageOps.exif_transpose(im).convert("RGB")
        return ImageOps.fit(im,(48,48),method=Image.Resampling.LANCZOS)

def add_portrait(guild,name,payload,path=None):
    names={h["name"].casefold():h["name"] for h in catalog()}
    name=names.get(clean(name,60).casefold())
    if not name: raise ValueError("Unknown hero name; use the catalog spelling.")
    im=portrait(payload)
    out=io.BytesIO(); im.save(out,format="PNG")
    raw=out.getvalue(); digest=hashlib.sha256(raw).hexdigest()
    with database(path) as db:
        if db.execute("SELECT count(*) FROM portraits WHERE guild=?",(str(guild),)).fetchone()[0]>=MAX_PORTRAITS and not db.execute("SELECT 1 FROM portraits WHERE guild=? AND digest=?",(str(guild),digest)).fetchone():
            raise ValueError("Portrait limit reached.")
        db.execute("INSERT OR REPLACE INTO portraits VALUES(?,?,?,?,?)",(str(guild),name,digest,raw,int(time.time())))
    return name

def match_portrait(guild,payload,path=None):
    target=portrait(payload).tobytes()
    with database(path) as db:
        rows=db.execute("SELECT name,image FROM portraits WHERE guild=?",(str(guild),)).fetchall()
    scores={}
    for name,raw in rows:
        with Image.open(io.BytesIO(raw)) as im: ref=im.convert("RGB").tobytes()
        distance=sum(abs(a-b) for a,b in zip(target,ref))/(255*len(target))
        scores[name]=min(distance,scores.get(name,1.0))
    ranked=sorted(scores.items(),key=lambda x:x[1])
    if not ranked: return None
    name,d=ranked[0]
    margin=ranked[1][1]-d if len(ranked)>1 else 1.
    # Conservative exact/crop-like matching. Not a trained image classifier.
    return name,d, bool(d<=.085 and (d<=.005 or len(ranked)>1 and margin>=.035))


def evaluate(guild,report_id,actual,path=None):
    report_id=report_id.strip().lower()
    actual=actual.strip().lower()
    if not re.fullmatch(r"[0-9a-f]{10,64}",report_id) or actual not in ("attacker","defender","draw"):
        raise ValueError("Use report ID and attacker, defender or draw.")
    with database(path) as db:
        rows=db.execute("SELECT digest,summary FROM battles WHERE guild=? AND digest LIKE ?",(str(guild),report_id+"%")).fetchall()
        if len(rows)!=1: raise ValueError("Report not found or ID ambiguous.")
        digest,summary=rows[0]
        matches=set(re.findall(r"Baseline model: (attacker|defender|draw|unresolved)\b",summary,re.I))
        predicted=next(iter(matches)).lower() if len(matches)==1 else "unavailable"
        db.execute("INSERT OR REPLACE INTO evaluations VALUES(?,?,?,?,?)",(str(guild),digest,actual,predicted,int(time.time())))
        db.execute("DELETE FROM evaluations WHERE guild=? AND digest NOT IN (SELECT digest FROM battles WHERE guild=?)",(str(guild),str(guild)))
    return predicted

def evaluation_stats(guild,path=None):
    with database(path) as db:
        rows=db.execute("SELECT actual,predicted FROM evaluations WHERE guild=?",(str(guild),)).fetchall()
    valid=[(a,p) for a,p in rows if p in ("attacker","defender","draw")]
    return len(rows),len(valid),sum(a==p for a,p in valid)
