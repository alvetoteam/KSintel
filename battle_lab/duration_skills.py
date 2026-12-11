"""Stateful skill duration alternatives, not proven server activation scope.
Source: https://kingshotdata.com/heroes/{jaeger,marlin,theia,alcar}/
One roll per army per turn; refresh or keep existing duration; no stacking
of repeated instances of the same chance skill. All are diagnostic hypotheses.
"""
from .hero_model import CATALOG
SPECS={
 "Jaeger:The Tempest":(103,(8,16,24,32,40),20,3),
 "Jaeger:The Resistance":(203,(10,20,30,40,50),20,2),
 "Marlin:Rumhead":(203,(10,20,30,40,50),20,2),
 "Theia:Forest Snare":(201,(8,16,24,32,40),20,3),
}
SUPPORTED_JOINERS={"Jaeger","Theia","Alcar"}
def leader_specs(entries,role):
    out=[]
    for entry in entries or []:
        name=entry["name"]
        for s,l in zip(CATALOG[name]["skills"],entry["levels"]):
            key=name+":"+s["name"]
            if l and key in SPECS and s.get("mode",role)==role:
                op,values,chance,duration=SPECS[key]
                out.append((key,op,values[l-1],chance,duration,None,(),1))
    return out

def joiner_specs(names):
    out=[];seen=set()
    for i,val in enumerate(names):
        name,sep,l=val.partition("@");l=int(l) if sep else 5
        if name not in SUPPORTED_JOINERS:continue
        # Duplicate chance skill sharing remains a community hypothesis.
        if name in ("Jaeger","Theia") and name in seen:continue
        seen.add(name)
        if name=="Alcar":
            out.append((f"joiner:{i}:Alcar:Rescuing Hands",111,14*l,100,2,"own",("infantry","archer"),5))
        else:
            key=name+":"+CATALOG[name]["skills"][0]["name"]
            op,values,chance,duration=SPECS[key]
            out.append(("joiner:"+key,op,values[l-1],chance,duration,None,(),1))
    return out

def resolve(specs,turn,state,roll,refresh):
    rows=[]
    for key,op,val,p,duration,scope,types,period in specs:
        until=state.get(key,0)
        if turn>=period and (turn-period)%period==0:
            if roll(key)*100<p and (refresh or turn>until):
                until=turn+duration-1
                state[key]=until
        if turn<=until:rows.append((op,val,scope,types))
    return tuple(rows)
