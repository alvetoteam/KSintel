"""TG7/TG8 base-stat diagnostic, using community estimates, not official coefficients.
https://strategicnoodle.com/kingshot/database/troops
"""
from statistics import mean
from .troop_model import TYPES,BASE
from .adviser import simulate,COUNTER
TG_BASE={
 ("infantry","T10",7):(658,1973),("infantry","T10",8):(691,2072),
 ("cavalry","T10",7):(1973,658),("cavalry","T10",8):(2072,691),
 ("archer","T10",7):(2631,493),("archer","T10",8):(2763,518),
 ("infantry","T11",7):(789,2368),("infantry","T11",8):(828,2486),
 ("cavalry","T11",7):(2368,789),("cavalry","T11",8):(2486,828),
 ("archer","T11",7):(3158,544),("archer","T11",8):(3316,571),
}
def base_stats(kind,tier,tg):
    if tg==0:return BASE[kind,tier]
    try:attack,health=TG_BASE[kind,tier,tg]
    except KeyError:raise ValueError("No sourced TG base coefficient for "+str((kind,tier,tg))) from None
    return {"attack":attack,"health":health,"defense":10,"lethality":10}
def pair_matrix(tier="T10",attack_tg=7,defend_tg=8):
    return [[round(base_stats(a,tier,attack_tg)["attack"]/base_stats(b,tier,defend_tg)["health"]*(1.1 if COUNTER[a]==b else 1),4) for b in TYPES] for a in TYPES]
def audit(profiles,actual):
    totals=[sum(p["counts"]) for p in profiles]
    denom=[n-a or n for n,a in zip(totals,actual)]
    if any(g not in (7,8) for p in profiles for i,gs in enumerate(p["groups"]) if p["counts"][i] for _,g,n in gs if n):
        raise ValueError("TG7/TG8 diagnostic applies only to supported grades")
    q=[{**p,"groups":tuple(tuple(("T10",g,n) for _,g,n in gs) for gs in p["groups"]),"tiers":("T10",)*3} for p in profiles]
    cases=(("prior mixed-tier assumptions",profiles,()),("T10-only sensitivity, TG skills only",q,()),("T10-only sensitivity, TG base + skills",q,("tg_base",)),("prior mixed-tier sensitivity, TG base + skills",profiles,("tg_base",)))
    result=[]
    for label,p,flags in cases:
        runs=[simulate(*p,seed=s,mechanics=("keyed_rolls",*flags)) for s in range(24)]
        errors=[max(100*abs(x-y)/d for x,y,d in zip(r["remaining"],actual,denom)) for r in runs]
        result.append({"label":label,"mean_residents":[round(mean(r["remaining"][i] for r in runs)) for i in (0,1)],"error":round(mean(errors),2),"class_remaining":[[round(mean(r["class_remaining"][i][j] for r in runs)) for j in range(3)] for i in (0,1)]})
    return {"cases":result,"matrix_tg7_vs_tg8":pair_matrix(),"matrix_tg8_vs_tg7":pair_matrix(attack_tg=8,defend_tg=7),"validated":False,"note":"TG base values are community estimates; T10-only is a sensitivity, not confirmed tier composition. Counts per TG grade remain unconfirmed."}
def format_audit(r):
    return "\n".join(["**TG7/TG8 coefficient audit | 24 seeds**"]+[f"{x['label']}: {x['error']:.2f}% | residents "+"/".join(f"{n:,}" for n in x["mean_residents"]) for x in r["cases"]]+[r["note"]])
