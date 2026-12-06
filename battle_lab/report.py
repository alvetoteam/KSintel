"""Validated observations only; no speculative combat formula."""
from dataclasses import dataclass, field

KINDS=("infantry","cavalry","archers")
STATS=("attack","defense","health","lethality")

@dataclass
class Side:
    name: str | None = None
    troops: dict = field(default_factory=dict)
    bonuses_percent: dict = field(default_factory=dict)
    heroes: list = field(default_factory=list)
    gear: list = field(default_factory=list)
    charms: list = field(default_factory=list)
    active_joiners: list = field(default_factory=list)
    buffs: list = field(default_factory=list)

@dataclass
class Report:
    kind: str
    attacker: Side | None = None
    defender: Side | None = None
    observed_winner: str | None = None

def compare(report: Report):
    if report.kind not in ("battle","scout"):
        raise ValueError("Unknown report type")
    out={"kind":report.kind,"observed_winner":report.observed_winner if report.kind=="battle" else None,"observed_differences":[],"missing":[],"prediction":None,"status":"insufficient_for_validated_pvp_prediction"}
    if report.attacker is None or report.defender is None:
        out["missing"].append("Both attacker and defender profiles are needed.")
        return out
    for troop in KINDS:
        for stat in STATS:
            key=f"{troop}.{stat}"
            a=report.attacker.bonuses_percent.get(key)
            d=report.defender.bonuses_percent.get(key)
            if a is None or d is None:
                out["missing"].append(key)
            else:
                out["observed_differences"].append({"stat":key,"attacker_percent":a,"defender_percent":d,"attacker_minus_defender_pp":a-d})
    return out
