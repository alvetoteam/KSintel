"""Reference case: visually matched leader identities and user-confirmed skill Lv5.
Community expected-value engine; NOT an exact replay. No fitting to the result.
Special Bonus panel includes role widgets in displayed stats; do not re-add them.
https://kingshot.wiki/heroes/weewoo
https://kingshotsim.com/skillmod
"""
from .buff_impact import profiles,JOINERS
from .hero_model import compile_leaders,CATALOG
from .adviser import simulate
from .validation import TOTALS,ACTUAL_REMAINING

LEADERS=(("Triton","Ava","Yang"),("Charles","Sophia","Wee & Woo"))
MODES=("attacker","defender")

def widget_audit():
    rows=[]
    for side,names in enumerate(LEADERS):
        for name in names:
            w=CATALOG[name]["widget"]
            rows.append((MODES[side],name,w["name"],w["mode"]==MODES[side]))
    return rows

def scenario(leaders=True,joiners=True):
    p=profiles(levels=5,joiners=(joiners,joiners))
    for i,names in enumerate(LEADERS):
        if leaders:
            # Raw widget +10 has level-five expedition skill, but its visible
            # role contribution is already in the report's Stat Bonuses.
            entries=[{"name":n,"levels":[5,5,5],"widget":0} for n in names]
            p[i]["compiled"],p[i]["omitted"]=compile_leaders(entries,MODES[i])
            p[i]["leader_names"]=names
    result=simulate(*p)
    remaining=result["remaining"]
    return {"winner":result["winner"],"residents":remaining,
            "removed":[n-r for n,r in zip(TOTALS,remaining)],
            "attacker_removed_error_pct":round(100*abs(remaining[0]-ACTUAL_REMAINING[0])/(TOTALS[0]-ACTUAL_REMAINING[0]),2),
            "omitted":[list(x["omitted"]) for x in p]}

def report():
    return {"leaders":LEADERS,"joiners":JOINERS,"expedition_level":5,
            "widget_raw_level":10,"widget_roles":widget_audit(),
            "joiners_only":scenario(False,True),"leaders_only":scenario(True,False),
            "both":scenario(True,True),"validated":False,"status":"legacy_hypothetical_sensitivity_only",
            "limitations":"Mixed tier assumptions; expected-value skill mappings; Sophia Terror omitted; exact per-round triggers and Masters effects unverified. Widgets not added again."}

if __name__=="__main__":
    import json
    print(json.dumps(report(),indent=2))
