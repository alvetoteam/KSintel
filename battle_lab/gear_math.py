"""Community reference arithmetic for Kingshot gear. Not a validated battle engine.
Sources:
https://kingshotoptimizer.com/hero-gear/references/stat-bonuses/
https://kingshotdata.com/database/mastery-forging/
https://kingshotoptimizer.com/hero-gear/references/imbuement-costs/
https://ks-toolkit.com/guides/hero-gear/
https://ks-toolkit.com/guides/exclusive-gear/
https://kingshot.net/database/governor-gear-infusion
https://kingshotoptimizer.com/governor-gear/references/
"""
from decimal import Decimal as D

def integer(value,low,high):
    return type(value) is int and low<=value<=high

def widget_skill_level(widget):
    # Conquest on odd levels; Expedition at 2,4,6,8,10.
    return widget//2 if integer(widget,0,10) else None

def hero_primary_bonus(color,enhancement,mastery):
    """enhancement = displayed + number, red track resets after ascension.
    Do not invent lower rarity stats or mastery when hidden.
    """
    if color not in ("purple","gold","red") or not integer(enhancement,0,100): return None
    if color=="purple":
        if enhancement>80 or mastery not in (None,0): return None
        return D("9")+D(".21")*enhancement
    if not integer(mastery,0,20): return None
    if color=="red" and mastery<10: return None
    base=D("15")+D(".35")*enhancement if color=="gold" else D("50")+D(".5")*enhancement
    return base*(1+D(".1")*mastery)

def imbuement_bonus(slot,stage):
    """stage = CONFIRMED completed imbuement checkpoint, not displayed enhancement.
    Only Expedition additions. Conquest bonuses deliberately excluded.
    """
    if slot not in ("helmet","armor","gloves","boots") or stage not in (0,20,40,60,80,100) or type(stage) is not int: return None
    primary,secondary=("attack","defense") if slot in ("helmet","armor") else ("defense","attack")
    return {primary: D(20 if stage>=20 else 0)+D(50 if stage>=100 else 0),secondary:D(30 if stage>=60 else 0)}

def infusion_multiplier(level):
    # Table covers 100 levels; actual available cap can differ by server age.
    return 1+D(".015")*level if integer(level,0,100) else None

# Separate per-star early tiers; subsequent sets share one threshold.
SET_BONUS={"purple":"5","purple t1":"6","gold":"7","gold t1":"8","gold t2":"9","gold t3":"10","red":"12","red t1":"14","red t2":"16.5","red t3":"19.5","red t4":"23","red t5":"26.5","red t6":"30"}
def set_key(tier,stars):
    if not isinstance(tier,str): return None
    t=tier.strip().casefold()
    if t=="green" and integer(stars,0,1): return (t,stars),D("2")+D(".5")*stars
    if t=="blue" and integer(stars,0,3): return (t,stars),D("3")+D(".5")*stars
    if t in SET_BONUS: return (t,None),D(SET_BONUS[t])
    return None

def governor_set(rows):
    # Full six distinct gear slots required. Mixed thresholds are deliberately
    # not extrapolated: community descriptions do not agree on stacking.
    if len(rows)!=6 or len({r.get("slot") for r in rows})!=6: return None
    keys=[set_key(r.get("tier"),r.get("stars")) for r in rows]
    if any(k is None for k in keys): return None
    if all(k==keys[0] for k in keys):
        return {"attack":keys[0][1],"defense":keys[0][1]}
    # Only report an unambiguous three-piece matched group; if two groups
    # qualify, require the in-game set bonus readout rather than guess.
    groups={k:keys.count(k) for k in keys}
    active=[k for k,n in groups.items() if n>=3]
    if len(active)==1: return {"attack":D(0),"defense":active[0][1]}
    return None
