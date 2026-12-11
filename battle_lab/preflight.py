"""Report completeness audit. Current engine is NOT validated.
Do not turn a successful extraction or an observed result into a prediction."""
from .adviser import BASE,TYPES,observed_stats,valid_joiner
from .hero_model import CATALOG,compile_leaders
from . import equipment,hero_comparison
from .layout import reconcile
from .special_bonuses import merge_panels
ENGINE_BLOCKERS=(
    "Exact decimal troop-level / Truegold mapping and mixed-tier depletion not validated.",
    "Masters effects and independent passive ledger (gear, research, pets, other sources) not connected to combat engine.",
    "Per-round triggers, targeting, stacking and casualty allocation incomplete.",
    "Independent replay validation not passed. Current formula is an approximation.",
)
def check_report(vision,pages,chosen,interrupted=None):
    from .ai_vision import merge
    missing=[];checks=[]
    def check(label,ok,reason):
        checks.append({"name":label,"ok":bool(ok)})
        if not ok:missing.append(reason)
    pm={p.get("page_index"):p for p in pages}
    check("Five OCR pages",set(pm)==set(range(1,6)),"Unread pages: "+", ".join(str(n) for n in range(1,6) if n not in pm))
    first=pm.get(1,{})
    totals,cards=reconcile(pages)
    check("Army totals",bool(totals and first.get("is_overview") and first.get("kind")=="battle"),"Page 1: both initial squad totals")
    outcomes=first.get("outcomes",{})
    keys=("Losses","Injured","Lightly Injured","Residents")
    good=bool(totals and all(isinstance(outcomes.get(k),(tuple,list)) and len(outcomes[k])==2 and all(type(n) is int and n>=0 for n in outcomes[k]) for k in keys))
    if good:good=all(sum(outcomes[k][i] for k in keys)==totals[i] for i in (0,1))
    check("Actual outcomes (scoring only)",good,"Page 1: casualty/resident rows must reconcile with initial counts")
    sides={s:merge(vision,s,chosen) for s in ("left","right")} if vision else {}
    check("Battle roles",len(sides)==2 and {r["role"] for r in sides.values()}=={"attacker","defender"},"Page 1: attacker and defender roles")
    check("Stat source",bool(sides and all(r.get("leader_name") for r in sides.values()) and any(r.get("role")=="defender" and r.get("bonus_source") for r in sides.values())),"Page 1: rally leader and defender bonus source")
    for role in ("attacker","defender"):
        rr=(chosen or {}).get(role,[])
        ok=len(rr)==4 and all(r.get("name") in CATALOG and type(r.get("level")) is int and 1<=r["level"]<=5 for r in rr)
        check(role.title()+" Joiners",ok,role.title()+": confirm four active first skills and levels")
        if ok:
            bad=[r["name"] for r in rr if not valid_joiner(r["name"]+"@"+str(r["level"]))]
            if bad:missing.append(role.title()+" unimplemented Joiner effects: "+", ".join(bad))
    for side in ("left","right"):
        r=sides.get(side,{})
        tag=(r.get("role") or side).title()
        hs=r.get("hero_comparison") or []
        check(tag+" heroes",len(hs)==3 and all(h.get("name") in CATALOG and h.get("hero_level") is not None and h.get("stars") is not None for h in hs),tag+": page 2 — hero identity, level and stars")
        ok=len(hs)==3 and all(h.get("name") in CATALOG and isinstance(h.get("skills"),list) and len(h["skills"])==len(CATALOG[h["name"]]["skills"]) and None not in h["skills"] and (not CATALOG[h["name"]]["widget"] or h.get("widget_level") is not None) for h in hs)
        check(tag+" skills / widgets",ok,tag+": page 2 — explicit Expedition skill and Widget levels; hero Lv/stars do not prove them")
        if ok and r.get("role"):
            try:
                _,omitted=compile_leaders([{"name":h["name"],"levels":h["skills"],"widget":(h.get("widget_level") or 0)//2} for h in hs],r["role"])
                if omitted:missing.append(tag+" unimplemented leader skills: "+", ".join(omitted))
            except (TypeError,ValueError,KeyError):missing.append(tag+": invalid leader skill configuration")
        check(tag+" Hero Gear",len(hs)==3 and all(all(h.get("gear",{}).get(slot) and None not in h["gear"][slot] for slot in hero_comparison.SLOTS) for h in hs),tag+": page 2 — 12 Hero Gear pieces and levels")
        gear=r.get("equipment") or []
        check(tag+" Governor Gear",set(x["slot"] for x in gear)==set(equipment.SLOTS) and all(equipment.piece_values(x)["attack"] is not None for x in gear),tag+": page 2 — six Governor Gear grades/stars")
        check(tag+" Charms",len(gear)==6 and all(x.get("charms") and None not in x["charms"] for x in gear),tag+": page 2 — all 18 Charm levels")
        card,verified=cards.get(side,(None,False))
        check(tag+" troop totals",bool(card and verified),tag+": page 4 — card counts reconcile with Overview")
        groups=r.get("groups") or [];counts=r.get("counts")
        known=bool(totals and groups and isinstance(counts,list) and len(counts)==3 and all(type(n) is int and n>=0 for n in counts) and sum(counts)==totals[side=="right"] and all((g.get("type"),g.get("tier")) in BASE and type(g.get("truegold")) is int and 0<=g["truegold"]<=10 and type(g.get("count")) is int and g["count"]>0 for g in groups))
        if known:known=all(sum(g["count"] for g in groups if g["type"]==t)==n for t,n in zip(TYPES,counts))
        check(tag+" exact tier/TG groups",known,tag+": exact class/tier/TG counts; aggregate displayed levels do not establish exact composition")
    try:observed_stats([tuple(row) for p in pages for row in p.get("observations",[])]);stats_ok=True
    except (TypeError,ValueError,KeyError):stats_ok=False
    check("12 paired Stat Bonuses",stats_ok,"Page 4: all 12 paired stat bonuses without conflicts")
    panel=merge_panels(pages)
    check("Special Bonuses read",bool(panel and panel.get("included_in_stat_bonuses") and panel.get("rows") and not panel.get("conflicts") and not panel.get("unread")),"Page 5: exact signed special-bonus rows and inclusion notice")
    from .battle_event import merge_events
    event=merge_events(pages)
    check("Battle event evidence",bool(event["event"]),"Battle event/phase not explicit or conflicting; confirm before calculating event-specific Master effects")
    check("Masters structured data",False,"Page 3: Master names, skill levels and exact effects need structured verification; currently notes only")
    if interrupted:missing.append(str(interrupted))
    return {"checks":checks,"missing":missing,"engine_blockers":list(ENGINE_BLOCKERS),"ready":not missing and not ENGINE_BLOCKERS}

def format_check(gate):
    lines=["**Preflight — "+("READY" if gate["ready"] else "NOT COMPLETE")+"**",
           f"Checks passed: {sum(r['ok'] for r in gate['checks'])}/{len(gate['checks'])}"]
    lines.extend("✓ "+r["name"] for r in gate["checks"] if r["ok"])
    if gate["missing"]:lines+=["**Missing / unverified inputs:**"]+["• "+x for x in gate["missing"]]
    if gate["engine_blockers"]:lines+=["**Engine limitations (not your upload):**"]+["• "+x for x in gate["engine_blockers"]]
    if not gate["ready"]:lines.append("No validated prediction or optimized lineup issued. Separate diagnostic hypotheses may be shown when replay inputs reconcile.")
    return "\n".join(lines)
