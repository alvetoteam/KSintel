"""Bounded fictional Kingshot what-if optimizer, independent of actual outcomes.
Preserves observed stats and troop-grade composition; absent classes stay absent.
Unconfirmed reserve counts are explicitly conditional, not owned inventory.
No automatic hero swaps: leader changes require complete replacement stats.
"""
from statistics import mean
from .adviser import simulate,TYPES,STATS,split,candidates
SCREEN=(0,1,2)
FINAL=tuple(range(24))
ROLES=("attacker","defender")
def formations(p,inventory=None):
    total=sum(p["counts"])
    if inventory is not None:
        if len(inventory)!=3 or any(type(x) is not int or x<n for x,n in zip(inventory,p["counts"])):
            raise ValueError("Inventory must cover observed troops")
    allowed=[bool(n) for n in p["counts"]]
    fs={tuple(p["counts"])}
    for a in range(0,101,20):
        for b in range(0,101-a,20):
            c=100-a-b
            ns=split(total,(a,b,c))
            if all(not n or allowed[i] for i,n in enumerate(ns)) and (inventory is None or all(n<=v for n,v in zip(ns,inventory))):
                fs.add(ns)
    return sorted(fs)
def evaluate(pair,side,seeds):
    runs=[simulate(*pair,seed=s) for s in seeds]
    n=sum(pair[side]["counts"]); m=sum(pair[1-side]["counts"])
    return {"wins":sum(r["winner"]==ROLES[side] for r in runs),"runs":len(runs),
            "unresolved":sum(r["winner"]=="unresolved" for r in runs),
            "mean_remaining":[round(mean(r["remaining"][i] for r in runs)) for i in (0,1)],
            "margin":mean(r["remaining"][side]/n-r["remaining"][1-side]/m for r in runs)}
def rank(r):return (r["wins"]/r["runs"],-r["unresolved"],r["margin"])
def pair_for(p,side,q,enemy=None):
    a=list(p);a[side]=q
    if enemy is not None:a[1-side]=enemy
    return a
def shortlist(p,side,inventory=None,pool=None):
    me=p[side]
    names=[me["joiners"]] if pool is None else candidates(me,pool)
    trials=[]
    for ns in formations(me,inventory):
        for j in names:
            q={**me,"counts":ns,"joiners":tuple(j)}
            trials.append((q,evaluate(pair_for(p,side,q),side,SCREEN)))
    return [q for q,r in sorted(trials,key=lambda x:rank(x[1]),reverse=True)[:3]]
def describe(q,me,result,inventory):
    return {"counts":list(q["counts"]),"ratio_pct":[round(100*n/sum(q["counts"]),2) for n in q["counts"]],
            "joiners":list(q["joiners"]),"leaders":list(q.get("leader_names",())),
            "extra_class_troops":[max(0,n-old) for n,old in zip(q["counts"],me["counts"])],
            "inventory_confirmed":inventory is not None or all(n<=old for n,old in zip(q["counts"],me["counts"])),
            "result":result}
def optimize_report(profiles,*,inventories=None,joiner_pools=None):
    """Both sides, fixed 24-seed finalists and bounded enemy response.
    Minimum requirement scans effective report-stat point deltas; no claim
    of physical gear/research feasibility or global optimum.
    """
    p=tuple(profiles)
    inventories=inventories or (None,None);joiner_pools=joiner_pools or (None,None)
    short=[shortlist(p,s,inventories[s],joiner_pools[s]) for s in (0,1)]
    out={"status":"conditional_model_only","validated":False,"seeds":list(FINAL),"sides":{}}
    for side in (0,1):
        me=p[side]; inv=inventories[side]
        baseline=evaluate(p,side,FINAL)
        finalists=[]
        for q in short[side]:
            direct=evaluate(pair_for(p,side,q),side,FINAL)
            responses=[evaluate(pair_for(p,side,q,e),side,SCREEN) for e in short[1-side]]
            worst_index=min(range(len(responses)),key=lambda i:rank(responses[i]))
            enemy=short[1-side][worst_index]
            response=evaluate(pair_for(p,side,q,enemy),side,FINAL)
            worst=min((direct,response),key=rank)
            finalists.append((q,direct,response,enemy,worst))
        q,direct,response,enemy,worst=max(finalists,key=lambda x:rank(x[4]))
        best=describe(q,me,direct,inv)
        best["tested_enemy_response"]={"counts":list(enemy["counts"]),"result":response}
        best["worst_tested_result"]=worst
        requirement=None
        if worst["wins"]==len(FINAL):
            requirement={"effective_stat_points":0,"stat":None,"result":worst}
        else:
            # Search independently for one effective stat increase. Same heroes,
            # army size, tier mix, and observed buff layer, no double counting.
            for delta in (25,50,100,150,200,300):
                feasible=[]
                for stat in STATS:
                    stats={t:{k:v+(delta if k==stat else 0) for k,v in vals.items()} for t,vals in q["stats"].items()}
                    if any(v>20000 for vals in stats.values() for v in vals.values()):continue
                    changed={**q,"stats":stats}
                    scr=[evaluate(pair_for(p,side,changed,e),side,SCREEN) for e in (p[1-side],enemy)]
                    if not all(r["wins"]==len(SCREEN) for r in scr):continue
                    tested=[evaluate(pair_for(p,side,changed,e),side,FINAL) for e in (p[1-side],enemy)]
                    if all(r["wins"]==len(FINAL) for r in tested):
                        feasible.append({"effective_stat_points":delta,"stat":stat,"result":min(tested,key=rank)})
                if feasible:
                    requirement=max(feasible,key=lambda r:rank(r["result"]));break
        maximum=max(finalists,key=lambda x:rank(x[1]))
        out["sides"][ROLES[side]]={"baseline":baseline,"best_formation":best,"minimum_tested_requirement":requirement,
            "maximum_vs_original":describe(maximum[0],me,maximum[1],inv),
            "limits":{"army_size":sum(me["counts"]),"known_classes":[t for t,n in zip(TYPES,me["counts"]) if n],
                      "inventory":list(inv) if inv is not None else None,"joiner_pool_confirmed":joiner_pools[side] is not None,
                      "leader_swaps":"not evaluated without verified replacement stats","research_gear_mapping":"requires actual levels and visible layers"}}
    return out
def format_optimizer(out):
    lines=["**Battle Optimizer | conditional what-if, not validated**"]
    for role,r in out["sides"].items():
        q=r["best_formation"];base=r["baseline"];w=q["worst_tested_result"];minimum=r["minimum_tested_requirement"]
        lines.append(role.title()+": baseline "+str(base["wins"])+"/"+str(base["runs"])+" simulated wins; best tested INF/CAV/ARC "+"/".join(str(x) for x in q["ratio_pct"])+"%; "+str(w["wins"])+"/"+str(w["runs"])+" against the harder tested response.")
        lines.append("Additional troops by class (availability unconfirmed unless stated): "+"/".join(map(str,q["extra_class_troops"]))+"; inventory confirmed: "+str(q["inventory_confirmed"]))
        lines.append("Minimum tested effective stat increase: "+(str(minimum["effective_stat_points"])+" points "+str(minimum["stat"] or "none") if minimum else "not found within tested +300 points")+". Not a specific gear upgrade.")
    lines.append("Fixed leaders and observed troop-grade mixtures. Tested grid, not exhaustive. Simulated win counts are not real-world probabilities or guarantees. No outcomes used to choose formations.")
    return "\n".join(lines)
