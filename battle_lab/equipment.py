"""Governor equipment catalog: source-attributed base bonuses, not extra report buffs."""
import json
from pathlib import Path
from decimal import Decimal
from functools import lru_cache
from .gear_math import infusion_multiplier,governor_set

SLOTS={"cloak":"infantry","breeches":"infantry","hood":"cavalry","charmstone":"cavalry","ring":"archer","staff":"archer"}
ALIASES={"necklace":"charmstone","accessory":"charmstone","coat":"cloak","pants":"breeches","cap":"hood","head":"hood","armor":"cloak","legs":"breeches","breaches":"breeches"}
ROOT=Path(__file__).parent/"data"/"snapshot"

@lru_cache(maxsize=1)
def tables():
    gear=json.loads((ROOT/"gear.json").read_text())["upgradeSteps"]
    charms=json.loads((ROOT/"charm.json").read_text())["charmLevels"]
    steps={(r["tier"].casefold(),r["stars"]):r for r in gear}
    levels={0:(0,0,100)}
    bonus=power=0
    for r in sorted(charms,key=lambda x:x["level"]):
        bonus+=r["statIncreasePct"]; power+=r["powerGained"]
        levels[r["level"]]=(bonus,power,r.get("confidence"))
    return steps,levels

def normalize_slot(name):
    if not isinstance(name,str): return None
    key=name.strip().casefold()
    key=ALIASES.get(key,key)
    return key if key in SLOTS else None

def read_piece(row):
    if not isinstance(row,dict): return None
    slot=normalize_slot(row.get("slot"))
    if not slot: return None
    tier=row.get("tier")
    tier=tier.strip()[:30] if isinstance(tier,str) else None
    if tier:
        # In-game rarity labels differ from the snapshot color keys.
        tier=tier.casefold().replace("legendary","red").replace("mythic","gold").replace("epic","purple")
        tier=tier.replace(" t0","")
    stars=row.get("stars")
    stars=stars if type(stars) is int and 0<=stars<=3 else None
    charms=row.get("charms")
    charms=[n if type(n) is int and 0<=n<=22 else None for n in charms] if isinstance(charms,list) and len(charms)==3 else None
    steps=row.get("charm_steps")
    steps=[n if type(n) is int and 0<=n<=4 else None for n in steps] if isinstance(steps,list) and len(steps)==3 else None
    infusion=row.get("infusion")
    infusion=infusion if type(infusion) is int and 0<=infusion<=100 else None
    strength=row.get("strength_level")
    strength=strength if type(strength) is int and 0<=strength<=10000 else None
    progress=row.get("partial_step")
    progress=progress if type(progress) is int and 0<=progress<=4 else None
    return {"slot":slot,"tier":tier,"stars":stars,"charms":charms,"charm_steps":steps,"infusion":infusion,
            "strength_level":strength,"partial_step":progress}

def collect(entries):
    """Merge per-slot evidence; conflicting fields remain unknown."""
    out={}
    for row in entries:
        row=read_piece(row)
        if row: out.setdefault(row["slot"],[]).append(row)
    result=[]
    for slot,rows in out.items():
        def unique(key):
            vals=[r[key] for r in rows if r[key] is not None]
            return vals[0] if vals and all(v==vals[0] for v in vals) else None
        result.append({"slot":slot,"tier":unique("tier"),"stars":unique("stars"),"charms":unique("charms"),"charm_steps":unique("charm_steps"),"infusion":unique("infusion"),"strength_level":unique("strength_level"),"partial_step":unique("partial_step")})
    return result

def piece_values(row):
    gear,levels=tables()
    step=gear.get(((row.get("tier") or "").casefold(),row.get("stars")))
    charms=row.get("charms")
    valid=charms is not None and all(n in levels for n in charms)
    factor=infusion_multiplier(row.get("infusion"))
    attack=Decimal(step["bonuses"]["attack"].rstrip("%")) if step else None
    defense=Decimal(step["bonuses"]["defense"].rstrip("%")) if step else None
    power=step["power_total"] if step else None
    progress=row.get("partial_step")
    key=((row.get("tier") or "").casefold(),row.get("stars"))
    # One verified intermediate preview from the user's in-game recording.
    # Never interpret API strength_level as a partial step without a mapping.
    status="full-grade reference; intermediate progress not known" if progress is None else "full grade"
    if progress not in (None,0):
        from .equipment_reference import governor
        stage=governor(*key,progress)
        if stage:
            attack=Decimal(str(stage["attack"]))
            defense=Decimal(str(stage["defense"]))
            power=stage["power"]
            status=stage["provenance"]
        else:
            attack=defense=power=None
            status="intermediate value unverified"
    return {"slot":row["slot"],"class":SLOTS[row["slot"]],"infusion_multiplier":factor,
            "attack":attack,"defense":defense,"gear_power":power,"progress_status":status,
            "gear_confidence":step.get("confidence") if step else None,
            "health":sum(levels[n][0] for n in charms) if valid else None,
            "lethality":sum(levels[n][0] for n in charms) if valid else None,
            "charm_power":sum(levels[n][1] for n in charms) if valid else None,
            "charm_confidence":min(levels[n][2] or 0 for n in charms) if valid else None}

def format_equipment(entries):
    rows=collect(entries)
    if not rows: return ["Governor gear/charm levels not reliably identified."]
    lines=["**Governor equipment — provisional base bonuses from KingshotPro (CC BY 4.0)**"]
    values=[piece_values(r) for r in rows]
    for r,v in zip(rows,values):
        label=r["slot"].title()
        tier=(r["tier"] or "?")+" / "+(str(r["stars"])+" stars" if r["stars"] is not None else "? stars")
        charms="/".join(str(n) if n is not None else "?" for n in r["charms"]) if r["charms"] else "?"
        g=(f"ATK +{v['attack']}%, DEF +{v['defense']}%, gear power "+(f"{v['gear_power']:,}" if v["gear_power"] is not None else "unknown")) if v["attack"] is not None else "gear bonus unknown"
        c=f"HP/Lethality +{v['health']}%, charm power {v['charm_power']:,}" if v["health"] is not None else "charm bonus unknown"
        factor=v["infusion_multiplier"]
        inf=f"Infusion Lv.{r['infusion']} x{factor:.3f}" if factor is not None else "Infusion unknown"
        if factor is not None and v["attack"] is not None:
            inf+=f"; infused ATK +{v['attack']*factor:.2f}%, DEF +{v['defense']*factor:.2f}%"
        progress=r.get("partial_step")
        strength=r.get("strength_level")
        lines.append(f"{label} ({v['class']}): {tier}; charms {charms}; {g}; {c}; {inf}; partial step {progress if progress is not None else '?'}; API strength {strength if strength is not None else '?'}; {v['progress_status']}.")
    for typ in ("infantry","cavalry","archer"):
        a=[v for v in values if v["class"]==typ]
        if len(a)==2:
            fields=[]
            for k in ("attack","defense","health","lethality"):
                if all(v[k] is not None for v in a): fields.append(f"{k.title()} +{sum(v[k] for v in a)}%")
            if fields: lines.append(typ.title()+" equipment subtotal: "+", ".join(fields)+".")
    sets=governor_set(rows)
    if sets is not None:
        lines.append(f"Community set estimate (all troop classes): ATK +{sets['attack']}%, DEF +{sets['defense']}%.")
    else: lines.append("Set bonus unknown or mixed thresholds; verify in-game.")
    lines.append("Source estimates; subtotals exclude set and infusion. Newest tiers and charm power need in-game confirmation. Do NOT add these again to displayed Stat Bonuses.")
    return lines
