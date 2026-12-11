"""Structured, scoped training observations; no raw images or automatic ground truth.
Actual results are stored separately from input evidence. No fit on a single case.
"""
import hashlib,json,time
from .knowledge_store import database
LIMIT=100
SCHEMA=1
def save_case(guild,user,digests,pages,vision,chosen,gate,path=None):
    # Do not allow incomplete image identities to overwrite another report.
    ids=sorted(digests)
    if len(ids)!=5 or [i for i,_ in ids]!=[1,2,3,4,5] or len({h for _,h in ids})!=5:
        raise ValueError("Five distinct report images required for a case")
    key=hashlib.sha256(json.dumps(ids,separators=(",",":")).encode()).hexdigest()
    # Never pass outcome totals to the predictor; observed text previews may also
    # contain outcomes, so retain only whitelisted input fields.
    allowed=("page_index","kind","is_overview","squads","troop_cards","observations","special_bonuses","sections","battle_event")
    evidence={"schema":SCHEMA,"ocr":[{k:p[k] for k in allowed if k in p} for p in pages],
              "vision":[{"page_index":p.get("page_index"),**{s:{k:v for k,v in p[s].items() if k in ("role","leader_name","bonus_source","equipment","hero_comparison","ratios","leaders","groups","counts")} for s in ("left","right")}} for p in vision],
              "master_notes":[n for p in vision if p.get("page_index")==3 for n in p.get("notes",[])],
              "confirmed_joiners":chosen,"provenance":"OCR and vision provisional; Joiners user-confirmed"}
    first=next((p for p in pages if p.get("page_index")==1),{})
    outcome={"outcomes":first.get("outcomes",{}),"banner":first.get("overview_outcome"),"winner_labels":first.get("winners",[]),"provenance":"OCR observation, not independently confirmed"}
    values=[json.dumps(x,ensure_ascii=False,separators=(",",":")) for x in (evidence,outcome,gate)]
    if sum(len(x) for x in values)>500_000:raise ValueError("Training case too large")
    with database(path) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS training_cases(guild TEXT,user TEXT,digest TEXT,inputs TEXT,actual TEXT,audit TEXT,updated INTEGER,PRIMARY KEY(guild,user,digest))""")
        # Same report + same user re-upload is a revision, not another independent example.
        db.execute("INSERT OR REPLACE INTO training_cases VALUES(?,?,?,?,?,?,?)",(str(guild),str(user),key,*values,int(time.time())))
        db.execute("DELETE FROM training_cases WHERE guild=? AND user=? AND digest NOT IN (SELECT digest FROM training_cases WHERE guild=? AND user=? ORDER BY updated DESC,rowid DESC LIMIT ?)",(str(guild),str(user),str(guild),str(user),LIMIT))
    return key
def recent_cases(guild,user,path=None):
    with database(path) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS training_cases(guild TEXT,user TEXT,digest TEXT,inputs TEXT,actual TEXT,audit TEXT,updated INTEGER,PRIMARY KEY(guild,user,digest))""")
        return [{"id":k,"inputs":json.loads(a),"actual":json.loads(b),"audit":json.loads(c)} for k,a,b,c in db.execute("SELECT digest,inputs,actual,audit FROM training_cases WHERE guild=? AND user=? ORDER BY updated DESC,rowid DESC LIMIT 5",(str(guild),str(user)))]
