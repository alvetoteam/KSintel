"""Battle event evidence, separate from attack/defend roles.
Only explicit event labels count. Coordinates, castles, troop icons and Master
portraits do not identify an event or prove a KVK battle phase.
"""
import re
LABELS={
 "normal":("map battle","wilderness battle","normal battle"),
 "kvk_battle":("kingdom of power battle phase","kingdom of power: battle phase","kingdom of powers battle phase","kvk battle phase"),
 "swordland":("swordland showdown","swordland summit league"),
 "bear":("bear hunt","bear trap"),
 "caravan_raid":("caravan raid","caravan defense"),
 "flamedragon":("flamedragon tyrant","flamedragon battlefield"),
 "eternity":("eternity's reach","eternitys reach","eternity’s reach"),
}
def detect(texts):
    labels=[]
    for t in texts:
        if not isinstance(t,str):continue
        t=" ".join(t.casefold().strip(" :").split())
        for event,names in LABELS.items():
            if t in names:labels.append((event,t))
    unique={e for e,t in labels}
    return {"event":next(iter(unique)) if len(unique)==1 else None,
            "labels":[{"event":e,"label":t} for e,t in sorted(set(labels))],
            "conflict":len(unique)>1}
def merge_events(pages):
    rows=[x for p in pages for x in p.get("battle_event",{}).get("labels",[])]
    result=detect([x["label"] for x in rows])
    if any(p.get("battle_event",{}).get("conflict") for p in pages):
        result.update(event=None,conflict=True)
    return result
def format_event(pages):
    e=merge_events(pages)
    if e["event"]:return "Battle event candidate: "+e["event"]+" | explicit OCR label; verify event before applying Master conditional skills."
    return "Battle event unconfirmed: provide the exact event/phase (normal map, KVK battle phase, Swordland, Bear, Caravan or Eternity). No event-specific Master buffs inferred."
