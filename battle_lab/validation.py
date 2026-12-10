"""Offline validation for an observed Kingshot in-game report.
No fitted skill multipliers. Mixed-tier cases are explicitly hypothetical.
The injury allocation hypothesis is tested against independently read rows.
"""
import json
from .adviser import TYPES,STATS,observed_stats,profile,simulate

TOTALS=(1401062,1024066)
ACTUAL_REMAINING=(854522,0)
ACTUAL_INJURED=(191294,358431)
ACTUAL_LIGHT=(355246,665635)
COUNTS=((650333,226226,524503),(517587,506479,0))
DISPLAY_TIERS=((10.8,10.4,10.7),(10.8,10.4,0))
BADGES=(7,8)
STAT_ROWS=[
 ("infantry attack",1757.5,2057.4),("infantry defense",1741.9,1853.2),
 ("infantry lethality",2559.1,2355.8),("infantry health",1926.6,2174.5),
 ("cavalry attack",1797.5,1902.0),("cavalry defense",1732.0,1715.1),
 ("cavalry lethality",2581.2,2244.1),("cavalry health",1706.8,1975.5),
 ("archer attack",1692.5,1947.5),("archer defense",1626.9,1735.5),
 ("archer lethality",2544.2,2344.4),("archer health",1690.1,2018.2)]
# Complete visible participant panels; no names/IDs or images stored.
# Rows: class, injured, lightly injured, residents. Losses = 0 in these rows.
OBSERVED_ROWS=(
 (164710,(("infantry",8498,15782,30623),("cavalry",0,0,54903),("archer",9487,17617,27800))),
 (211872,(("infantry",16398,30452,59087),("cavalry",0,0,21187),("archer",14643,27194,42911))),
 (96610,(("infantry",6025,11188,0),("cavalry",27789,51608,0))),
 (123218,(("infantry",26901,49957,0),("cavalry",16226,30134,0))),
)

def classify_no_losses(removed,numerator=35,denominator=100):
    """Report-specific hypothesis. No claim about other battle types."""
    if type(removed) is not int or removed<0 or not 0<=numerator<=denominator or denominator<=0:
        raise ValueError("Invalid casualty split")
    injured=(removed*numerator+denominator-1)//denominator
    return injured,removed-injured

def verify_observed():
    checks=[]
    for initial,rows in OBSERVED_ROWS:
        reconciled=sum(i+l+r for _,i,l,r in rows)==initial
        checks.append((reconciled,sum(classify_no_losses(i+l)==(i,l) for _,i,l,_ in rows),len(rows)))
    return {"participants":len(checks),"reconciled":sum(x[0] for x in checks),
            "row_matches":sum(x[1] for x in checks),"rows":sum(x[2] for x in checks)}

def hypothetical_profile(side,mixed=True,tier="T10"):
    """Only a sensitivity scenario: assumes display average comes exclusively
    from T10 and T11 and that a displayed side badge applies uniformly.
    Neither assumption is established by screenshots.
    """
    counts=list(COUNTS[side])
    groups=[]
    for t,n,avg in zip(TYPES,counts,DISPLAY_TIERS[side]):
        if not n: continue
        if mixed:
            hi=round(n*(avg-10))
            groups.extend({"type":t,"tier":base,"truegold":BADGES[side],"count":c}
                          for base,c in (("T10",n-hi),("T11",hi)) if c)
        else: groups.append({"type":t,"tier":tier,"truegold":BADGES[side],"count":n})
    return profile({"counts":counts,"tiers":[tier]*3,"truegold":[BADGES[side]]*3,
                    "joiners":[],"leader_effects":{},"groups":groups},
                   observed_stats(STAT_ROWS)[side],("attacker","defender")[side])

def benchmark():
    cases=[]
    for label,mixed,tier in (("Uniform T10",False,"T10"),("Uniform T11",False,"T11"),("Hypothetical T10/T11 mix",True,"T10")):
        result=simulate(hypothetical_profile(0,mixed,tier),hypothetical_profile(1,mixed,tier))
        remaining=list(result["remaining"])
        removed=[n-r for n,r in zip(TOTALS,remaining)]
        error=[r-a for r,a in zip(remaining,ACTUAL_REMAINING)]
        cases.append({"scenario":label,"winner":result["winner"],"remaining":remaining,"removed":removed,
                      "remaining_error":error,"attacker_removed_error_pct":round(100*abs(error[0])/(TOTALS[0]-ACTUAL_REMAINING[0]),2)})
    return {"actual":{"remaining":ACTUAL_REMAINING,"injured":ACTUAL_INJURED,"lightly_injured":ACTUAL_LIGHT},
            "observed_rows":verify_observed(),"scenarios":cases,"validated":False,
            "limitations":"Exact troop groups, active hero/joiner levels and RNG unavailable. No damage coefficient fitted to this report. Injury counts require participant/tier allocation, not just army totals."}

def format_benchmark():
    b=benchmark(); v=b["observed_rows"]
    lines=["**Battle Validation | offline, no AI cost**",
           f"Actual residents: {ACTUAL_REMAINING[0]:,} / {ACTUAL_REMAINING[1]:,}",
           f"Participant totals: {v['reconciled']}/{v['participants']} reconciled.",
           f"35% round-up rule: {v['row_matches']}/{v['rows']} visible rows matched (this report only)."]
    for r in b["scenarios"]:
        lines.append(f"{r['scenario']}: {r['winner']}; residents {r['remaining'][0]:,}/{r['remaining'][1]:,}; attacker removed error {r['attacker_removed_error_pct']:.2f}%.")
    lines.extend(["**Not validated.** These are sensitivity scenarios, not exact replay.",b["limitations"]])
    return "\n".join(lines)

if __name__=="__main__": print(json.dumps(benchmark(),indent=2))
