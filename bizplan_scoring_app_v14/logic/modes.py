from dataclasses import dataclass
from typing import Dict

ModeName = str  # "bank" | "grant" | "crowdfund" | "angel"


@dataclass(frozen=True)
class ModeConfig:
    name: ModeName
    weights_total: Dict[str, int]
    weights_finance: Dict[str, int]
    weights_pm: Dict[str, int]
    weights_pr: Dict[str, int]
    weights_7s: Dict[str, int]
    primary_question: str


MODE_CONFIGS: Dict[ModeName, ModeConfig] = {
    "bank": ModeConfig(
        name="bank",
        weights_total={"seven_s": 25, "finance": 40, "pm": 20, "pr": 15},
        weights_finance={"dscr": 15, "equity_ratio": 8, "runway_months": 7, "payback": 5, "monthly_cf": 5},
        weights_pm={"execution_power": 5, "fixed_cost_control": 5, "kpi_management": 4, "schedule_quality": 3, "supply_stability": 3},
        weights_pr={"market_data": 4, "evidence": 4, "customer_specificity": 3, "channel_certainty": 2, "moat_clarity": 2},
        weights_7s={"strategy": 5, "structure": 4, "systems": 4, "skills": 3, "staff": 3, "shared_value": 3, "style": 3},
        primary_question="返せるか",
    ),
    "grant": ModeConfig(
        name="grant",
        weights_total={"seven_s": 35, "finance": 15, "pm": 20, "pr": 30},
        weights_finance={"dscr": 5, "equity_ratio": 4, "runway_months": 3, "monthly_cf": 3},
        weights_pm={"execution_power": 5, "schedule_quality": 5, "kpi_management": 4, "supply_stability": 3, "fixed_cost_control": 3},
        weights_pr={"esg_fit": 8, "market_data": 6, "evidence": 6, "customer_specificity": 4, "brand_trust": 3, "channel_certainty": 3},
        weights_7s={"style": 10, "shared_value": 8, "staff": 6, "skills": 5, "systems": 3, "strategy": 2, "structure": 1},
        primary_question="政策適合か",
    ),
    "crowdfund": ModeConfig(
        name="crowdfund",
        weights_total={"seven_s": 25, "finance": 10, "pm": 20, "pr": 45},
        weights_finance={"runway_months": 4, "monthly_cf": 3, "equity_ratio": 3},
        weights_pm={"schedule_quality": 6, "execution_power": 5, "supply_stability": 4, "kpi_management": 3, "fixed_cost_control": 2},
        weights_pr={"customer_specificity": 10, "evidence": 10, "channel_certainty": 10, "brand_trust": 7, "moat_clarity": 5, "market_data": 3},
        weights_7s={"shared_value": 10, "style": 7, "staff": 3, "skills": 2, "strategy": 2, "systems": 1, "structure": 0},
        primary_question="応援したいか",
    ),
    "angel": ModeConfig(
        name="angel",
        weights_total={"seven_s": 40, "finance": 15, "pm": 25, "pr": 20},
        weights_finance={"monthly_cf": 5, "runway_months": 4, "equity_ratio": 4, "dscr": 2},
        weights_pm={"execution_power": 10, "kpi_management": 6, "schedule_quality": 5, "supply_stability": 2, "fixed_cost_control": 2},
        weights_pr={"moat_clarity": 8, "evidence": 6, "channel_certainty": 4, "market_data": 2},
        weights_7s={"strategy": 12, "skills": 12, "shared_value": 6, "systems": 4, "staff": 4, "structure": 2, "style": 0},
        primary_question="10倍になるか",
    ),
}
