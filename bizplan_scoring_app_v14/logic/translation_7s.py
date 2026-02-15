from dataclasses import dataclass
from typing import Dict

def clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))

@dataclass(frozen=True)
class SevenS:
    strategy: int
    structure: int
    systems: int
    shared_value: int
    skills: int
    staff: int
    style: int

    @staticmethod
    def from_dict(d: Dict[str, int]) -> "SevenS":
        return SevenS(
            strategy=int(d.get("strategy", 3)),
            structure=int(d.get("structure", 3)),
            systems=int(d.get("systems", 3)),
            shared_value=int(d.get("shared_value", 3)),
            skills=int(d.get("skills", 3)),
            staff=int(d.get("staff", 3)),
            style=int(d.get("style", 3)),
        )

@dataclass(frozen=True)
class Translation:
    shock_adjust: float
    fixed_mult: float
    gross_adj: float
    fixed_reduction_cap_mult: float

def build_translation(seven: SevenS) -> Translation:
    avg_shock = (seven.strategy + seven.staff + seven.shared_value + seven.style) / 4.0
    d = avg_shock - 3.0
    shock_adjust = clamp(d * 0.02, -0.04, +0.04)

    avg_fixed = (seven.structure + seven.systems + seven.style) / 3.0
    d2 = avg_fixed - 3.0
    fixed_mult = 1.00 + clamp(d2 * (-0.03), -0.06, +0.06)

    avg_gross = (seven.skills + seven.shared_value) / 2.0
    d3 = avg_gross - 3.0
    gross_adj = clamp(d3 * 0.01, -0.02, +0.02)

    avg_cap = (seven.systems + seven.style) / 2.0
    d4 = avg_cap - 3.0
    fixed_reduction_cap_mult = 1.0 + clamp(d4 * 0.05, -0.10, +0.10)

    return Translation(
        shock_adjust=shock_adjust,
        fixed_mult=fixed_mult,
        gross_adj=gross_adj,
        fixed_reduction_cap_mult=fixed_reduction_cap_mult,
    )
