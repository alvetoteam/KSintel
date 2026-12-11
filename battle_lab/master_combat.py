"""Numeric Master event and capacity ledger. Reference facts only.
Historical report troop counts and observed stat bonuses already include
their applicable sources. Do not add the ledger to damage.
"""
from .battle_event import LABELS
PROGRESSION=(0,2,4,6,9,12,15,18,21,24,27,30)
CAPACITY=(0,300,600,1000,1500,2000,3000,4000,5500,7000,8500,10000)
# event, level cap, output fields, cumulative values by level
RULES={
 ("Cassia","Horn of Valor"):(None,11,("deployment",),CAPACITY),
 ("Cassia","Firepower to Win"):(None,20,("attack","defense"),tuple(.5*i for i in range(21))),
 ("Cassia","Commando"):(None,20,("health","lethality"),tuple(.5*i for i in range(21))),
 ("Cassia","Inspiring Mobilization"):(None,20,("rally_capacity",),tuple(5000*i for i in range(21))),
 ("Olander","Battlefield Insight"):("kvk_battle",11,("attack","defense"),PROGRESSION),
 ("Olander","Combat Fervor"):("kvk_battle",20,("health","lethality"),tuple(1.5*i for i in range(21))),
 ("Olander","Combined Arms"):("kvk_battle",20,("rally_capacity",),tuple(7500*i for i in range(21))),
 ("Guinevere","Holy Sword Domain"):("swordland",11,("attack","defense"),PROGRESSION),
 ("Guinevere","Royal Guidance"):("swordland",20,("health","lethality"),tuple(1.5*i for i in range(21))),
 ("Guinevere","Call of Round Table"):("swordland",20,("rally_capacity",),tuple(7500*i for i in range(21))),
 ("Aena","Beneficent Mogul"):("caravan_raid",11,("attack","defense"),PROGRESSION),
 ("Isnor","Old Hand"):("eternity",11,("health","lethality"),PROGRESSION),
 ("Isnor","Survival Skills"):("eternity",10,("deployment",),tuple(5000*i for i in range(11))),
 ("Valora","Hunter Instinct"):("bear",11,("self_bear_points",),PROGRESSION),
 ("Valora","Dance of the Hunt"):("bear",10,("rally_capacity",),tuple(30000*i for i in range(11))),
 ("Valora","Savage Advantage"):("bear",10,("deployment",),tuple(3000*i for i in range(11))),
}
def audit(entries,event,*,near_holy_sword=None,confirmed=False):
    if event is not None and event not in LABELS:raise ValueError("Unknown event")
    rows=[];seen=set()
    for r in entries:
        key=(r.get("master"),r.get("skill"));level=r.get("level")
        if key in seen:raise ValueError("Duplicate master skill")
        seen.add(key)
        if key not in RULES:raise ValueError("Unmapped Master skill")
        required,cap,fields,values=RULES[key]
        if type(level) is not int or not 0<=level<=cap:raise ValueError("Unknown or invalid Master skill level")
        eligible=True if required is None else None if not confirmed or event is None else event==required
        if key==("Guinevere","Holy Sword Domain") and eligible is True:
            eligible=near_holy_sword if type(near_holy_sword) is bool else None
        rows.append({"master":key[0],"skill":key[1],"level":level,"event":required,"eligible":eligible,
                     "reference_values":dict.fromkeys(fields,values[level]),
                     "source":"https://ks-toolkit.com/data/masters/"+key[0].lower()+"/"})
    return {"event":event,"confirmed":confirmed,"rows":rows,"note":"Diagnostic only. Capacity changes cannot increase recorded troop counts. Bear points are not PvP damage. Event/skill evidence and stacking needed before any reconstruction; observed report stats unchanged."}

def search_reference(query):
    import json
    q=query.casefold()
    docs=[]
    for (name,skill),(event,cap,fields,values) in RULES.items():
        if name.casefold() in q or skill.casefold() in q or "master" in q:
            docs.append(("Master "+name+" / "+skill,json.dumps({"event":event,"fields":fields,"max_level":cap,"values_by_level_including_zero":values,"source":"https://ks-toolkit.com/data/masters/"+name.lower()+"/"},separators=(",",":"))))
    return docs
