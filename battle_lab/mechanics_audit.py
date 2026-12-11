"""Source-driven alternatives; not a fit of hidden skill probabilities."""
from statistics import mean
from .adviser import simulate

SEEDS=tuple(range(24))
VARIANTS=(
    ("previous round model",()),
    ("paired RNG only",("keyed_rolls",)),
    ("discrete cavalry Ambusher",("keyed_rolls","discrete_bypass")),
    ("discrete cavalry + TG/Volley rolls",("keyed_rolls","discrete_bypass","round_troop_procs")),
    ("discrete cavalry + TG/Volley + fatigue hypothesis",("keyed_rolls","discrete_bypass","round_troop_procs","fatigue")),
    ("discrete cavalry + TG/Volley + Yang pity hypothesis",("keyed_rolls","discrete_bypass","round_troop_procs","ambush_pity")),
    ("discrete cavalry + TG/Volley + Yang Ambush op101",("keyed_rolls","discrete_bypass","round_troop_procs","yang_op101")),
    ("discrete cavalry + TG/Volley + Yang Ambush op103",("keyed_rolls","discrete_bypass","round_troop_procs","yang_op103")),
)
def audit(profiles,actual):
    totals=[sum(p["counts"]) for p in profiles]
    denom=[n-a or n for n,a in zip(totals,actual)]
    rows=[]
    for label,flags in VARIANTS:
        runs=[simulate(*profiles,seed=s,mechanics=flags) for s in SEEDS]
        errs=[max(100*abs(x-y)/d for x,y,d in zip(r["remaining"],actual,denom)) for r in runs]
        rows.append({"label":label,"flags":list(flags),"error":round(mean(errs),2),
                     "mean_residents":[round(mean(r["remaining"][i] for r in runs)) for i in (0,1)],
                     "range":[[min(r["remaining"][i] for r in runs),max(r["remaining"][i] for r in runs)] for i in (0,1)],
                     "mean_class_remaining":[[round(mean(r["class_remaining"][i][j] for r in runs)) for j in range(3)] for i in (0,1)],
                     "unresolved":sum(r["winner"]=="unresolved" for r in runs)})
    return {"actual":list(actual),"seeds":list(SEEDS),"scenarios":rows,"validated":False,
            "note":"Community source mechanics and unverified scope alternatives; no variant automatically promoted. Compare independent cases."}

def format_audit(result):
    lines=["**Mechanics audit | 24 fixed seeds**"]
    for r in result["scenarios"]:
        lines.append(r["label"]+": "+f"{r['error']:.2f}% | mean survivors "+"/".join(f"{v:,}" for v in r["mean_residents"]))
    lines.append(result["note"])
    return "\n".join(lines)

if __name__=="__main__":
    import json
    from .reference_lineup import reference_profiles
    from .validation import ACTUAL_REMAINING
    print(json.dumps(audit(reference_profiles(),ACTUAL_REMAINING),indent=2))
