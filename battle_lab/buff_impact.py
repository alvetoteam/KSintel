"""Reference-case buff sensitivity. Game simulation only, not exact replay.

Report's displayed stats already include special bonuses. Hold those stats
fixed at baseline. To compare a toggle, apply only the ratio of new to old
layer factors, never re-add the observed special bonuses. Layer attribution
is a documented community hypothesis; individual source details aren't visible.
https://kingshotsim.com/methodology
https://centurygames.helpshift.com/hc/en/140-kingshot/faq/9125-combat-faq-1783436100/
"""
from copy import deepcopy
from .validation import hypothetical_profile,ACTUAL_REMAINING,TOTALS
from .adviser import TYPES,STATS,simulate,joiner_effect,effects,skillmod

# Candidate identities from participant portraits, not confirmed skill slots.
JOINERS=(("Yeonwoo","Triton","Triton","Amadeus"),
         ("Hilde","Triton","Gordon","Gordon"))
# Within each side use a distinct toggle for each recorded buff.
FLAGS=tuple(f"{side}_{name}" for side in ("attacker","defender")
            for name in ("squad","enemy_down","role","turret"))

def layer_factors(enabled=FLAGS):
    enabled=set(enabled)
    if not enabled.issubset(FLAGS): raise ValueError("Unknown buff toggle")
    out=[]
    for side,enemy in (("attacker","defender"),("defender","attacker")):
        f={}
        for stat in STATS:
            # Assumption: displayed +20 and opponent -20 for ATK/DEF share
            # a layer. Role and turret effects are modeled as separate layers.
            squad=.20 if side+"_squad" in enabled else 0
            down=.20 if enemy+"_enemy_down" in enabled and stat in ("attack","defense") else 0
            role=(.30 if side=="attacker" and stat=="lethality" else
                  .15 if side=="defender" and stat in ("attack","lethality","health") else 0)
            role=role if side+"_role" in enabled else 0
            turret=.12 if stat=="lethality" and side+"_turret" in enabled else 0
            f[stat]=(1+squad-down)*(1+role)*(1+turret)
        out.append(f)
    return out

def select_joiners(entries):
    """Sort confirmed first skills by level, then join order; exclude leader.
    Unknown levels prevent automatic selection, including when unseen
    participants may outrank displayed candidates.
    """
    if any(not isinstance(r,dict) or type(r.get("order")) is not int or type(r.get("level")) is not int or not 1<=r["level"]<=5 for r in entries if not r.get("leader")):
        raise ValueError("Confirmed first-skill levels and order required")
    return tuple(r["name"]+"@"+str(r["level"]) for r in sorted(
        (r for r in entries if not r.get("leader")),key=lambda r:(-r["level"],r["order"]))[:4])

def profiles(enabled=FLAGS,levels=5,joiners=(True,True)):
    if type(levels) is not int or not 1<=levels<=5: raise ValueError("Use skill level 1–5")
    before=layer_factors(); after=layer_factors(enabled)
    out=[]
    for i in range(2):
        p=deepcopy(hypothetical_profile(i))
        for t in TYPES:
            for stat in STATS:
                v=p["stats"][t][stat]
                if before[i][stat]!=after[i][stat]:
                    p["stats"][t][stat]=(100+v)*after[i][stat]/before[i][stat]-100
        p["joiners"]=tuple(n+"@"+str(levels) for n in JOINERS[i]) if joiners[i] else ()
        out.append(p)
    return out

def run_case(label,enabled=FLAGS,levels=5,joiners=(True,True)):
    p=profiles(enabled,levels,joiners)
    r=simulate(*p)
    remaining=r["remaining"]
    return {"label":label,"winner":r["winner"],"remaining":remaining,
            "removed":[n-v for n,v in zip(TOTALS,remaining)],
            "attacker_error_pct":round(100*abs(remaining[0]-ACTUAL_REMAINING[0])/(TOTALS[0]-ACTUAL_REMAINING[0]),2)}

def benchmark():
    base=run_case("Candidate joiners Lv5, observed buffs")
    cases=[base,run_case("No joiner skills",joiners=(False,False)),
           run_case("Candidate joiners Lv3",levels=3)]
    for flag in FLAGS:
        cases.append(run_case("OFF "+flag,tuple(f for f in FLAGS if f!=flag)))
    for i,side in enumerate(("attacker","defender")):
        cases.append(run_case("OFF "+side+" joiner skills",joiners=tuple(j!=i for j in range(2))))
    for c in cases:
        c["removed_delta"]=[n-b for n,b in zip(c["removed"],base["removed"])]
    return cases

def format_report():
    rows=benchmark()
    lines=["**Buff Impact | reference battle, hypothetical**",
           "Joiner candidates: Yeonwoo / Triton x2 / Amadeus vs Hilde / Triton / Gordon x2.",
           "Assume Lv5 unless stated, unknown leader skills omitted. Mixed tier scenario; no exact replay.",
           "Observed special bonuses already included. Toggle only changes layer ratios (community hypothesis).",
           "Positive delta = more removed troops; A/D = attacker/defender.",
           f"Baseline: {rows[0]['winner']}; residents {rows[0]['remaining'][0]:,}/{rows[0]['remaining'][1]:,}."]
    for c in rows[1:]:
        lines.append(f"{c['label']}: {c['winner']} | delta A/D {c['removed_delta'][0]:+,}/{c['removed_delta'][1]:+,}")
    lines.append("0% report entries inactive; no assumed chance procs. Not a verified casualty prediction.")
    return "\n".join(lines)

if __name__=="__main__":
    import json
    print(json.dumps(benchmark(),indent=2))
