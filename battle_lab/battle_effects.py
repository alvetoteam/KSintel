"""Offline battle-factor index and directional reconciliation. No network on replay."""
import json,re
from pathlib import Path
from .special_bonuses import merge_panels,effects_by_role
ROOT=Path(__file__).parent/"data"
DATA=json.loads((ROOT/"battle_effects_reference.json").read_text())
def pet_value(name,level):
    p=next((p for p in DATA["pets"] if p["name"].casefold()==name.casefold()),None)
    if p is None or type(level) is not int or not 0<=level<=len(p["levels"]):raise ValueError("Unknown pet or skill level")
    return {**p,"value":p["levels"][level-1] if level else 0}
def fountain(level):
    if type(level) is not int or not 0<=level<=10:raise ValueError("Invalid fountain level")
    out={}
    for r in DATA["fountain"]:
        if r["level"]<=level:
            for k,v in r.items():
                if k!="level":out[k]=out.get(k,0)+v
    return out
def report_audit(pages,left_role):
    panel=merge_panels(pages)
    if not panel:return {"status":"no_panel","effects":[],"note":"No activation inferred"}
    rows=effects_by_role(panel,left_role)
    for r in rows:
        if r["source"]=="pet_skill" and r["active"]:
            recipient="own" if r["owner"]==r["recipient"] else "enemy"
            r["reference_candidates"]=[{"pet":p["name"],"skill":p["skill"],"level":i+1} for p in DATA["pets"] if p["stat"]==r["stat"] and p["recipient"]==recipient for i,v in enumerate(p["levels"]) if abs(v-abs(r["percent"]))<.001]
        r["included_in_observed_stats"]=panel["included_in_stat_bonuses"]
    return {"status":"partial" if panel["conflicts"] or panel["unread"] else "observed","effects":rows,"conflicts":panel["conflicts"],"unread":panel["unread"],"note":"Matching pet value is a candidate, not proof of identity. Do not reapply observed rows."}
def search_reference(query):
    q=query.casefold();out=[]
    def add(label,obj):out.append((label,json.dumps(obj,ensure_ascii=False,separators=(",",":"))))
    for p in DATA["pets"]:
        if p["name"].casefold() in q or p["skill"].casefold() in q:
            add("Battle pet "+p["name"],p)
    if re.search(r"\b(pets?|pet_skill|pet penalty|pet buffs?)\b",q):
        add("Pet combat levels [name,stat,recipient,values]",[[p["name"],p["stat"],p["recipient"],p["levels"]] for p in DATA["pets"]])
    if "fountain" in q or "island" in q or "oasis" in q:add("Island Fountain levels",DATA["fountain"])
    if "tyrant" in q or "flamedragon" in q or "title" in q:add("Tyrant titles",DATA["titles"]);add("Flamedragon event skills",DATA["fd_skills"])
    if "skin" in q:add("Skin caps",DATA["skin_caps"])
    if "helga" in q or "amadeus" in q:add("Account-wide hero passives",DATA["account_passives"])
    if "territory" in q:add("Territory garrison",DATA["territory"])
    if "city buff" in q or "consumable" in q:add("City bonuses",DATA["city_buff"])
    for r in DATA["categories"]:
        if r["id"].replace("_"," ") in q:add("Factor "+r["id"],r)
    return out
