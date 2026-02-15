from dataclasses import dataclass
from typing import Dict, Any

from logic.modes import MODE_CONFIGS, ModeName
from logic.translation_7s import SevenS, build_translation, clamp

@dataclass(frozen=True)
class InputNumbers:
    sales_plan: float
    gross_margin: float
    var_rate: float
    fixed_monthly: float
    depreciation: float
    pbt: float
    interest: float
    principal: float
    equity: float
    total_fund: float
    cash: float

def _score_0_100_from_ratio(x: float, lo: float, hi: float) -> float:
    if hi == lo:
        return 0.0
    return clamp((x - lo) / (hi - lo) * 100.0, 0.0, 100.0)

def _score_dscr(dscr: float) -> float:
    return _score_0_100_from_ratio(dscr, 1.0, 1.5)

def _score_equity_ratio(r: float) -> float:
    return _score_0_100_from_ratio(r, 0.10, 0.30)

def _score_runway(months: float) -> float:
    return _score_0_100_from_ratio(months, 3.0, 9.0)

def compute_finance_metrics_base(inp: InputNumbers) -> Dict[str, float]:
    denom = inp.principal + inp.interest
    dscr = (inp.pbt + inp.depreciation + inp.interest) / denom if denom > 0 else 0.0
    equity_ratio = (inp.equity / inp.total_fund) if inp.total_fund > 0 else 0.0
    runway = (inp.cash / inp.fixed_monthly) if inp.fixed_monthly > 0 else 0.0
    return {"dscr": dscr, "equity_ratio": equity_ratio, "runway_months": runway}

def compute_finance_metrics_translated(inp: InputNumbers, seven: SevenS, base_shock: float = -0.30) -> Dict[str, float]:
    t = build_translation(seven)
    fixed_m = inp.fixed_monthly * t.fixed_mult
    gross = clamp(inp.gross_margin + t.gross_adj, 0.0, 0.95)
    var_rate = clamp(inp.var_rate, 0.0, 0.95)
    contrib = max(0.0, gross - var_rate)

    shock = clamp(base_shock + t.shock_adjust, -0.50, -0.05)
    sales_s = inp.sales_plan * (1.0 + shock)
    fixed_y = fixed_m * 12.0
    pbt_s = sales_s * contrib - fixed_y

    denom = inp.principal + inp.interest
    dscr_shock = (pbt_s + inp.depreciation + inp.interest) / denom if denom > 0 else 0.0

    base = compute_finance_metrics_base(inp)
    return {
        **base,
        "shock_rate_translated": shock,
        "fixed_mult_translated": t.fixed_mult,
        "gross_adj_translated": t.gross_adj,
        "dscr_shock_translated": dscr_shock,
        "fixed_reduction_cap_mult": t.fixed_reduction_cap_mult,
    }

def weighted_points_from_scores(scores_0_100: Dict[str, float], weights_points: Dict[str, int]) -> float:
    total = 0.0
    for k, pts in weights_points.items():
        s = float(scores_0_100.get(k, 0.0) or 0.0)
        total += (s * pts) / 100.0
    return total

def compute_mode_total(
    mode: ModeName,
    inp: InputNumbers,
    manual_scores: Dict[str, float],
    seven_s_scores_1to5: Dict[str, int],
) -> Dict[str, Any]:
    cfg = MODE_CONFIGS[mode]
    seven = SevenS.from_dict(seven_s_scores_1to5)

    fm_base = compute_finance_metrics_base(inp)
    finance_scores_base = {
        "dscr": _score_dscr(fm_base["dscr"]),
        "equity_ratio": _score_equity_ratio(fm_base["equity_ratio"]),
        "runway_months": _score_runway(fm_base["runway_months"]),
        "payback": float(manual_scores.get("payback", 0) or 0),
        "monthly_cf": float(manual_scores.get("monthly_cf", 0) or 0),
    }

    fm_tr = compute_finance_metrics_translated(inp, seven)
    finance_scores_tr = {
        "dscr": _score_dscr(fm_tr["dscr"]),
        "equity_ratio": _score_equity_ratio(fm_tr["equity_ratio"]),
        "runway_months": _score_runway(fm_tr["runway_months"]),
        "payback": float(manual_scores.get("payback", 0) or 0),
        "monthly_cf": float(manual_scores.get("monthly_cf", 0) or 0),
    }

    def s_to_100(v: int) -> float:
        return clamp((v - 1) / 4 * 100.0, 0.0, 100.0)

    seven_scores = {k: s_to_100(int(seven_s_scores_1to5.get(k, 3))) for k in cfg.weights_7s.keys()}
    pm_scores = {k: float(manual_scores.get(k, 0) or 0) for k in cfg.weights_pm.keys()}
    pr_scores = {k: float(manual_scores.get(k, 0) or 0) for k in cfg.weights_pr.keys()}

    total_7s = weighted_points_from_scores(seven_scores, cfg.weights_7s)
    total_fin_base = weighted_points_from_scores(finance_scores_base, cfg.weights_finance)
    total_fin_tr = weighted_points_from_scores(finance_scores_tr, cfg.weights_finance)
    total_pm = weighted_points_from_scores(pm_scores, cfg.weights_pm)
    total_pr = weighted_points_from_scores(pr_scores, cfg.weights_pr)

    base_total = total_7s + total_fin_base + total_pm + total_pr
    tr_total = total_7s + total_fin_tr + total_pm + total_pr

    return {
        "mode": mode,
        "primary_question": cfg.primary_question,
        "base": {
            "finance_metrics": fm_base,
            "finance_points": total_fin_base,
            "pm_points": total_pm,
            "pr_points": total_pr,
            "seven_s_points": total_7s,
            "total": base_total,
        },
        "translated": {
            "finance_metrics": fm_tr,
            "finance_points": total_fin_tr,
            "pm_points": total_pm,
            "pr_points": total_pr,
            "seven_s_points": total_7s,
            "total": tr_total,
        },
    }
