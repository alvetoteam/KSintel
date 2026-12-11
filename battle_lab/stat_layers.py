"""Separate visible stat bonuses from hidden combat skills.
Official combat FAQ: hero skills independent of displayed bonuses.
Community layer model: https://kingshotsim.com/stat-bonuses
No inferred sources or active layers. Observed report totals are authoritative
for a replay; reconstructed totals require independently supplied full inputs.
"""
import math
from copy import deepcopy
TYPES=("infantry","cavalry","archer")
STATS=("attack","defense","health","lethality")

def matrix(rows,lo=-99,hi=20000):
    if not isinstance(rows,dict) or set(rows)!=set(TYPES):
        raise ValueError("All three troop classes required")
    out={}
    for t in TYPES:
        if not isinstance(rows[t],dict) or set(rows[t])!=set(STATS):
            raise ValueError("All four stats required for "+t)
        out[t]={}
        for k,v in rows[t].items():
            if isinstance(v,bool):raise ValueError("Invalid stat value")
            v=float(v)
            if not math.isfinite(v) or not lo<=v<=hi:raise ValueError("Invalid stat value")
            out[t][k]=v
    return out

def uniform(v=0):
    return {t:{s:v for s in STATS} for t in TYPES}

def factors(layers):
    """Explicit territory and active-layer percentages only.
    A matching own buff and enemy penalty are netted inside their own layer.
    Different independently identified layers multiply. No inferred stacking.
    """
    if not isinstance(layers,dict) or set(layers)!={"confirmed","territory","active"} or layers["confirmed"] is not True:
        raise ValueError("Confirmed complete visible layers required (explicit zero when inactive)")
    territory=matrix(layers["territory"],0,500)
    if any(territory[t][s] for t in TYPES for s in ("health","lethality")):
        raise ValueError("Territory layer is attack/defense only")
    active=layers["active"]
    if not isinstance(active,list) or len(active)>20:raise ValueError("Invalid active layer list")
    out={t:{s:1+territory[t][s]/100 for s in STATS} for t in TYPES}
    names=set()
    for r in active:
        if not isinstance(r,dict) or set(r)!={"name","own","enemy_penalty"} or not isinstance(r["name"],str) or not r["name"].strip() or r["name"] in names:
            raise ValueError("Unique explicit active layer names required")
        names.add(r["name"])
        own=matrix(r["own"],0,500)
        penalty=matrix(r["enemy_penalty"],0,500)
        for t in TYPES:
            for s in STATS:
                factor=1+(own[t][s]-penalty[t][s])/100
                if factor<=0:raise ValueError("Nonpositive active layer")
                out[t][s]*=factor
    return out

def prepare(observed,mode="report",passive_sources=None,layers=None):
    if mode=="report":
        if passive_sources is not None:
            raise ValueError("Do not add passive sources to observed report bonuses")
        stats=matrix(observed)
        return stats,{"source":"observed_report","visible_layers":deepcopy(layers),"applied_passive_sources":[],"status":"observed_stat_bonuses_used_once"}
    if mode!="reconstructed":raise ValueError("Unknown stat source")
    # Import locally to avoid a module import cycle.
    from .replay_audit import player_ledger
    ledger=player_ledger(passive_sources)
    if not ledger["complete"]:
        raise ValueError("Reconstruction missing passive sources: "+", ".join(ledger["missing"]))
    fact=factors(layers)
    stats=matrix({t:{s:(100+float(ledger["known_passive"][t][s]))*fact[t][s]-100 for s in STATS} for t in TYPES})
    return stats,{"source":"reconstructed","visible_layers":deepcopy(layers),"applied_passive_sources":ledger["accepted"],"status":"community_layer_model_not_official"}

def apply_delta(stats,kind,delta,layers):
    """Gear/research what-if only; change the additive base, not final report.
    d(final %) = d(base %) × known territory/active layer factors.
    Missing layer evidence is not silently treated as 1.
    """
    factor=factors(layers)
    out=matrix(stats)
    if kind not in TYPES or set(delta)!=set(STATS):raise ValueError("Invalid stat delta")
    for s in STATS:
        out[kind][s]+=float(delta[s])*factor[kind][s]
    return matrix(out)
