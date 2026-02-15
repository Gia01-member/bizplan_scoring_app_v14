def clamp(x, lo=0.0, hi=100.0):
    return max(lo, min(hi, x))

def score_dscr(dscr: float, lo=1.0, hi=1.5) -> float:
    if hi == lo:
        return 0.0
    return clamp((dscr - lo) / (hi - lo) * 100.0)

def score_ratio(r: float, lo: float, hi: float) -> float:
    if hi == lo:
        return 0.0
    return clamp((r - lo) / (hi - lo) * 100.0)

def score_runway(months: float, lo=3.0, hi=9.0) -> float:
    if hi == lo:
        return 0.0
    return clamp((months - lo) / (hi - lo) * 100.0)

def score_all(metrics: dict, manual_overrides: dict | None = None) -> dict:
    """
    Returns:
      category: loan(0-40), numeric(0-25), pm(0-20), pr(0-15)
      total: 0-100
    manual_overrides can include keys:
      numeric_1,numeric_2,numeric_3, pm_1,pm_2,pm_3, pr_1,pr_2,pr_3 (0-100)
    """
    manual_overrides = manual_overrides or {}

    # Loan (40): DSCR 15, equity 8, runway 7, conservative_black 10
    s_dscr = score_dscr(metrics["dscr"])
    s_eq = score_ratio(metrics["equity_ratio"], 0.10, 0.30)
    s_run = score_runway(metrics["runway_months"])
    s_black = 100.0 if metrics["conservative_black"] == 1 else 0.0

    loan = (s_dscr*15 + s_eq*8 + s_run*7 + s_black*10) / 100.0  # 0-40

    # Manual categories defaults to 0 unless filled
    n1 = float(manual_overrides.get("numeric_1", 0) or 0)
    n2 = float(manual_overrides.get("numeric_2", 0) or 0)
    n3 = float(manual_overrides.get("numeric_3", 0) or 0)
    numeric = (n1*8 + n2*8 + n3*9) / 100.0  # 0-25

    p1 = float(manual_overrides.get("pm_1", 0) or 0)
    p2 = float(manual_overrides.get("pm_2", 0) or 0)
    p3 = float(manual_overrides.get("pm_3", 0) or 0)
    pm = (p1*7 + p2*7 + p3*6) / 100.0  # 0-20

    r1 = float(manual_overrides.get("pr_1", 0) or 0)
    r2 = float(manual_overrides.get("pr_2", 0) or 0)
    r3 = float(manual_overrides.get("pr_3", 0) or 0)
    pr = (r1*5 + r2*5 + r3*5) / 100.0  # 0-15

    total = loan + numeric + pm + pr
    return {
        "items": {
            "loan_dscr": s_dscr,
            "loan_equity": s_eq,
            "loan_runway": s_run,
            "loan_black": s_black,
            "numeric_1": n1, "numeric_2": n2, "numeric_3": n3,
            "pm_1": p1, "pm_2": p2, "pm_3": p3,
            "pr_1": r1, "pr_2": r2, "pr_3": r3,
        },
        "category": {"loan": loan, "numeric": numeric, "pm": pm, "pr": pr},
        "total": total
    }


def stress_dscr(metrics: dict, shock: float) -> float:
    """Compute DSCR under revenue shock using contribution margin approximation.
    shock: e.g., 0.8 for -20%, 0.7 for -30%
    Assumption: fixed costs unchanged; variable costs scale with sales.
    We reconstruct an approximate PBT from base inputs using:
      PBT ≈ Sales*(gross_margin - var_rate) - fixed_y
    where fixed_y is inferred from metrics["fixed_monthly"] if present.
    In this app, metrics already includes inputs; we pass inputs separately via metrics["inputs"] when available.
    """
    inp = metrics.get("inputs") or {}
    sales = float(inp.get("sales_plan", 0) or 0)
    gross = float(inp.get("gross_margin", 0.5) or 0.5)
    var_rate = float(inp.get("var_rate", 0.2) or 0.2)
    fixed_m = float(inp.get("fixed_monthly", 0) or 0)
    fixed_y = fixed_m * 12.0

    da = float(inp.get("depreciation", 0) or 0)
    interest = float(inp.get("interest", 0) or 0)
    principal = float(inp.get("principal", 0) or 0)

    contrib = max(0.0, gross - var_rate)
    sales_s = sales * shock
    # approximate pbt under shock
    pbt_s = sales_s * contrib - fixed_y
    denom = principal + interest
    numer = pbt_s + da + interest
    return (numer / denom) if denom > 0 else 0.0

def reverse_actions_for_target(metrics: dict, shock: float, target_dscr: float = 1.2) -> dict:
    """Return shortfall and required levers to reach target DSCR under a shock.
    Levers:
      - fixed_reduction_monthly
      - gross_margin_improve_points (percentage points)
      - sales_increase_annual
      - principal_reduction_annual (to reach target with same numerator)
      - equity_needed_for_ratio (optional) and cash_needed_for_runway (optional)
    """
    inp = metrics.get("inputs") or {}
    sales = float(inp.get("sales_plan", 0) or 0)
    gross = float(inp.get("gross_margin", 0.5) or 0.5)
    var_rate = float(inp.get("var_rate", 0.2) or 0.2)
    fixed_m = float(inp.get("fixed_monthly", 0) or 0)
    fixed_y = fixed_m * 12.0

    da = float(inp.get("depreciation", 0) or 0)
    interest = float(inp.get("interest", 0) or 0)
    principal = float(inp.get("principal", 0) or 0)

    equity = float(inp.get("equity", 0) or 0)
    total_fund = float(inp.get("total_fund", 0) or 0)
    cash = float(inp.get("cash", 0) or 0)

    contrib = gross - var_rate
    if contrib < 0:
        contrib = 0.0

    sales_s = sales * shock
    pbt_s = sales_s * contrib - fixed_y
    denom = principal + interest
    numer = pbt_s + da + interest
    curr = (numer / denom) if denom > 0 else 0.0

    numer_needed = target_dscr * denom
    shortfall = max(0.0, numer_needed - numer)

    fixed_reduction_monthly = shortfall / 12.0

    gm_improve_points = (shortfall / sales_s) if sales_s > 0 else 0.0  # points in ratio; multiply 100 for %
    sales_increase_annual = (shortfall / contrib) if contrib > 0 else 0.0

    # If we can't increase numerator, reduce principal needed to meet target (keep interest)
    principal_needed = max(0.0, (numer / target_dscr) - interest) if target_dscr > 0 else principal
    principal_reduction_annual = max(0.0, principal - principal_needed)

    # Equity ratio target (optional): 30%
    equity_ratio_target = 0.30
    equity_needed_for_ratio = max(0.0, equity_ratio_target * total_fund - equity) if total_fund > 0 else 0.0

    # Runway target 9 months (optional)
    runway_target = 9.0
    cash_needed_for_runway = max(0.0, runway_target * fixed_m - cash) if fixed_m > 0 else 0.0

    return {
        "shock": shock,
        "target_dscr": target_dscr,
        "current_dscr": curr,
        "shortfall_annual": shortfall,
        "fixed_reduction_monthly": fixed_reduction_monthly,
        "gross_margin_improve_points": gm_improve_points,
        "sales_increase_annual": sales_increase_annual,
        "principal_reduction_annual": principal_reduction_annual,
        "equity_needed_for_ratio": equity_needed_for_ratio,
        "cash_needed_for_runway": cash_needed_for_runway,
    }
