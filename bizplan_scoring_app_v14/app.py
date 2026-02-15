import streamlit as st
import pandas as pd
from logic.metrics import compute_metrics_from_inputs
from logic.scoring import score_all, reverse_actions_for_target
from logic.rubric import level_and_taxonomy
from logic.mode_scoring import InputNumbers, compute_mode_total
from report.pdf import build_pdf_report

st.set_page_config(page_title="融資通過｜事業計画スコアリング", layout="wide")

st.title("融資通過｜事業計画スコアリング")
st.caption("数値入力（Excel/手入力）→主要指標→採点→判定→改善ToDo→PDFまで。手動採点はチェックリストで半自動化できます。")

with st.sidebar:
    st.header("1) 入力方法")
    input_mode = st.radio("選択", ["Excelテンプレをアップロード", "画面で手入力（簡易）"])
    st.markdown("---")
    st.header("2) 手動採点の方法")
    manual_mode = st.radio("選択", ["チェックリスト（推奨）", "数値で直接入力（0-100）"])
    st.markdown("---")
    st.header("3) 資金調達モード")
    fund_mode = st.radio("資金調達モード", ["bank", "grant", "crowdfund", "angel"], index=0)
    st.caption("銀行=返済 / 助成金=政策 / クラファン=共感 / エンジェル=成長")
    st.markdown("---")
    st.header("4) 7S（1〜5）")
    seven_s = {
        "strategy": st.slider("Strategy", 1, 5, 3),
        "structure": st.slider("Structure", 1, 5, 3),
        "systems": st.slider("Systems", 1, 5, 3),
        "shared_value": st.slider("Shared Value", 1, 5, 3),
        "skills": st.slider("Skills", 1, 5, 3),
        "staff": st.slider("Staff", 1, 5, 3),
        "style": st.slider("Style", 1, 5, 3),
    }
    prefer_excel_checklist = st.checkbox("Excelのチェックリスト結果を優先（アップロード時）", value=False)
    prefer_excel_7s = st.checkbox("Excelの7Sを優先（アップロード時）", value=True)
    st.markdown("---")
    make_pdf = st.checkbox("PDFレポートを生成する", value=True)

def render_inputs_form():
    st.subheader("手入力（簡易）")
    col1, col2, col3 = st.columns(3)
    with col1:
        sales = st.number_input("売上（計画）[年]", min_value=0.0, value=0.0, step=100000.0)
        factor = st.number_input("売上保守係数", min_value=0.0, max_value=1.0, value=0.7, step=0.05)
        gross = st.number_input("粗利率", min_value=0.0, max_value=1.0, value=0.5, step=0.05)
        var_rate = st.number_input("変動費率", min_value=0.0, max_value=1.0, value=0.2, step=0.05)
    with col2:
        fixed_m = st.number_input("固定費（月）[円]", min_value=0.0, value=0.0, step=50000.0)
        da = st.number_input("減価償却費[年]", min_value=0.0, value=0.0, step=10000.0)
        pbt = st.number_input("税引前利益[年]", value=0.0, step=10000.0)
        interest = st.number_input("支払利息[年]", min_value=0.0, value=0.0, step=1000.0)
    with col3:
        principal = st.number_input("借入元金返済額[年]", min_value=0.0, value=0.0, step=10000.0)
        equity = st.number_input("自己資金[円]", min_value=0.0, value=0.0, step=100000.0)
        total_fund = st.number_input("総調達額[円]", min_value=0.0, value=0.0, step=100000.0)
        cash = st.number_input("手元資金[円]", min_value=0.0, value=0.0, step=100000.0)

    return {
        "sales_plan": sales,
        "sales_factor": factor,
        "gross_margin": gross,
        "fixed_monthly": fixed_m,
        "var_rate": var_rate,
        "depreciation": da,
        "pbt": pbt,
        "interest": interest,
        "principal": principal,
        "equity": equity,
        "total_fund": total_fund,
        "cash": cash,
    }


def read_mode_and_7s_from_excel(file):
    """Read fund mode from Sheet_MODE!B3 and 7S from Sheet_7S (if present)."""
    import openpyxl
    wb = openpyxl.load_workbook(file, data_only=True)
    mode = None
    seven = None
    if "Sheet_MODE" in wb.sheetnames:
        ws = wb["Sheet_MODE"]
        mode = ws["B3"].value
        if mode:
            mode = str(mode).strip()
    if "Sheet_7S" in wb.sheetnames:
        ws = wb["Sheet_7S"]
        seven = {}
        for r in range(3, 10):
            k = ws.cell(r, 1).value
            v = ws.cell(r, 2).value
            if k:
                try:
                    seven[str(k).strip()] = int(v)
                except Exception:
                    seven[str(k).strip()] = 3
    return mode, seven


def read_inputs_from_excel(file) -> dict:
    import openpyxl
    wb = openpyxl.load_workbook(file, data_only=True)
    ws = wb["Sheet_A_入力"]
    labels = {row[0].value: row[1].value for row in ws.iter_rows(min_row=3, max_row=15, min_col=1, max_col=2)}
    return {
        "sales_plan": float(labels.get("売上（計画）[年]", 0) or 0),
        "sales_factor": float(labels.get("売上保守係数（例：0.7）", 0.7) or 0.7),
        "gross_margin": float(labels.get("粗利率（例：0.5）", 0.5) or 0.5),
        "fixed_monthly": float(labels.get("固定費（月）[円]", 0) or 0),
        "var_rate": float(labels.get("変動費率（売上比）", 0.2) or 0.2),
        "depreciation": float(labels.get("減価償却費[年]", 0) or 0),
        "pbt": float(labels.get("税引前利益[年]", 0) or 0),
        "interest": float(labels.get("支払利息[年]", 0) or 0),
        "principal": float(labels.get("借入元金返済額[年]", 0) or 0),
        "equity": float(labels.get("自己資金[円]", 0) or 0),
        "total_fund": float(labels.get("総調達額（自己資金＋借入＋補助金等）[円]", 0) or 0),
        "cash": float(labels.get("手元資金（現金同等物）[円]", 0) or 0),
    }


def read_checklist_scores_from_excel(file) -> dict:
    """Compute manual scores from checklist rows.
    v8: prefer Sheet_B_チェック_{mode} if Sheet_MODE exists; fallback to Sheet_B_チェック.
    """
    import openpyxl
    wb = openpyxl.load_workbook(file, data_only=True)

    mode, _seven = read_mode_and_7s_from_excel(file)

    sheet = None
    if mode in ("bank","grant","crowdfund","angel"):
        name = f"Sheet_B_チェック_{mode}"
        if name in wb.sheetnames:
            sheet = wb[name]
    if sheet is None:
        if "Sheet_B_チェック" not in wb.sheetnames:
            return {}
        sheet = wb["Sheet_B_チェック"]

    header_row = 3
    headers = {}
    for c in range(1, 30):
        v = sheet.cell(header_row, c).value
        if v:
            headers[str(v).strip()] = c

    col_yes = headers.get("Yes/No(0/1)", 3)
    col_weight = headers.get("重み", 4)
    col_tag = headers.get("備考", 6)

    tag_counts = {}
    for r in range(4, sheet.max_row + 1):
        tag = sheet.cell(r, col_tag).value
        if not tag:
            continue
        tag = str(tag).strip()
        yn = sheet.cell(r, col_yes).value
        w = sheet.cell(r, col_weight).value
        try:
            yn = int(yn)
        except Exception:
            yn = 0
        try:
            w = float(w)
        except Exception:
            w = 1.0
        if yn != 1:
            continue
        tag_counts[tag] = tag_counts.get(tag, 0.0) + w

    def to_score(tag: str, maxn: float = 3.0) -> float:
        return round((tag_counts.get(tag, 0.0) / maxn) * 100.0, 0)

    out = {
        "payback": to_score("payback"),
        "monthly_cf": to_score("monthly_cf"),
        "market_data": to_score("market_data"),
        "moat_clarity": to_score("moat_clarity"),
        "brand_trust": to_score("brand_trust"),
        "esg_fit": to_score("esg_fit"),
        "schedule_quality": to_score("schedule_quality"),
        "supply_stability": to_score("supply_stability"),
        "execution_power": to_score("execution_power"),
        "fixed_cost_control": to_score("fixed_cost_control"),
        "kpi_management": to_score("kpi_management"),
        "customer_specificity": to_score("customer_specificity"),
        "channel_certainty": to_score("channel_certainty"),
        "evidence": to_score("evidence"),
        # legacy fallback
        "numeric_2": to_score("投資回収"),
        "numeric_3": to_score("資金繰り"),
        "pm_1": to_score("人的実行力"),
        "pm_2": to_score("固定費管理"),
        "pm_3": to_score("KPI管理"),
        "pr_1": to_score("顧客具体性"),
        "pr_2": to_score("チャネル確度"),
        "pr_3": to_score("実績・証拠"),
    }
    return out

    ws = wb["Sheet_B_チェック"]
    # Find the summary table header "キー" row
    key_row = None
    for r in range(1, ws.max_row+1):
        if ws.cell(r,1).value == "キー":
            key_row = r
            break
    if not key_row:
        return {}
    overrides = {}
    for r in range(key_row+1, key_row+1+9):
        key = ws.cell(r,1).value
        score = ws.cell(r,4).value
        if key and score is not None:
            # key like "numeric_1（P/L整合）"
            k = str(key).split("（")[0]
            overrides[k] = float(score)
    # Map to scoring keys
    return {
        "numeric_1": overrides.get("numeric_1", 0),
        "numeric_2": overrides.get("numeric_2", 0),
        "numeric_3": overrides.get("numeric_3", 0),
        "pm_1": overrides.get("pm_1", 0),
        "pm_2": overrides.get("pm_2", 0),
        "pm_3": overrides.get("pm_3", 0),
        "pr_1": overrides.get("pr_1", 0),
        "pr_2": overrides.get("pr_2", 0),
        "pr_3": overrides.get("pr_3", 0),
    }




def read_evidences_from_excel(file) -> list[dict]:
    """Read evidence type/url/memo from Sheet_B_チェック. Only Yes=1 rows are included."""
    import openpyxl
    wb = openpyxl.load_workbook(file, data_only=True)
    if "Sheet_B_チェック" not in wb.sheetnames:
        return []
    ws = wb["Sheet_B_チェック"]
    evidences = []
    for r in range(4, ws.max_row+1):
        cat = ws.cell(r,1).value
        if isinstance(cat,str) and cat.startswith("自動生成スコア"):
            break
        if cat is None:
            continue
        yn = ws.cell(r,3).value
        etype = ws.cell(r,7).value  # G
        url = ws.cell(r,8).value    # H
        memo = ws.cell(r,9).value   # I
        if yn == 1 and (etype or url or memo):
            evidences.append({
                "category": str(cat or ""),
                "item": str(ws.cell(r,2).value or ""),
                "type": str(etype or "未分類"),
                "url": str(url or ""),
                "memo": str(memo or ""),
            })
    return evidences

def checklist_ui() -> dict:
    st.subheader("チェックリスト（Yes/No）→手動採点を自動生成")
    st.caption("各ブロック3項目。Yesが多いほどスコアが上がります。必要なら後で数値で上書きも可能。")
    blocks = [
        ("numeric_1", "数値整合｜P/L整合", [
            "売上→粗利→費用→利益が1枚で整合（根拠あり）",
            "保守売上（×0.7等）でもP/Lが崩れない説明がある",
            "固定費と変動費の定義が明確（内訳・見積根拠）",
        ]),
        ("numeric_2", "数値整合｜投資回収", [
            "投資内訳と投資効果（売上/削減）が結び付いている",
            "回収期間（Payback）が算出され妥当性を説明できる",
            "最悪ケースでも回収/延伸の説明がある",
        ]),
        ("numeric_3", "数値整合｜資金繰り", [
            "月次資金繰り表（入金/支払/返済/残高）がある",
            "入金サイト/支払サイト/在庫回転が反映されている",
            "返済（元金/利息）が月次CFに落ちている",
        ]),
        ("pm_1", "PM｜人的実行力", [
            "役割分担（経営者/スタッフ/外注）が明確",
            "採用/外注の時期が月次計画に入っている",
            "不足スキルの補完策（提携/外注/研修）が明記",
        ]),
        ("pm_2", "PM｜固定費管理", [
            "固定費の段階投入（最小固定費→拡張）が設計されている",
            "見直し余地（代替案）がある",
            "キャッシュ優先順位（支払順・守る費目）が明確",
        ]),
        ("pm_3", "PM｜KPI管理", [
            "KPIツリー（リード→商談→受注→継続）がある",
            "測定方法と頻度（週次/月次）が明記",
            "数値が落ちた時の改善アクションが定義されている",
        ]),
        ("pr_1", "PR｜顧客具体性", [
            "顧客像（誰が/どの場面で/何に困り/なぜ払う）が1枚で説明",
            "ターゲット規模が第三者データで示されている",
            "競合比較（価格/提供範囲/差別化）が表である",
        ]),
        ("pr_2", "PR｜チャネル確度", [
            "獲得チャネルが特定（紹介/広告/提携/イベント等）",
            "チャネル別のCPA/成約率/LTV仮説がある（概算可）",
            "販売プロセス（見積→契約→納品→請求→回収）が明確",
        ]),
        ("pr_3", "PR｜実績・証拠", [
            "テスト販売/予約/LOI/紹介状/既存取引などの証拠がある",
            "顧客の声/ケース（Before→After）がある",
            "提示価格の根拠（相場/競合/原価/価値）が説明できる",
        ]),
    ]
    overrides = {}
    for key, title, items in blocks:
        with st.expander(title, expanded=False):
            yes = 0
            for it in items:
                if st.checkbox(it, key=f"{key}:{it}"):
                    yes += 1
            overrides[key] = round(yes/len(items)*100, 0)
            st.write(f"→ 自動スコア：{overrides[key]:.0f} / 100")
    return overrides


def mode_specific_checklist_ui(fund_mode: str) -> dict:
    """
    モード別に不足しがちな評価項目をチェックリストで0-100に半自動化します。
    各スコアは3項目（Yes数/3×100）。
    返すキーは mode_scoring / modes.py の項目名に合わせています。
    """
    st.subheader("モード別チェック（追加）")
    st.caption("モードで重視される項目だけ表示します。各ブロック3項目でスコア化（0-100）。")

    blocks = []

    # --- Finance (manual) ---
    # payback / monthly_cf are used across bank/grant/angel/crowdfund (weights differ)
    blocks += [
        ("payback", "投資回収（Payback/ROI）", [
            "投資内訳と効果（売上/削減）が紐づいている",
            "回収期間を算出し、妥当性を説明できる",
            "売上未達ケースでも回収シナリオがある",
        ]),
        ("monthly_cf", "月次資金繰り整合", [
            "月次の資金繰り表（入金/支払/返済/残高）がある",
            "入金サイト/支払サイトが反映されている",
            "返済（元金/利息）が月次CFに落ちている",
        ]),
    ]

    # --- PR by mode ---
    if fund_mode == "bank":
        blocks += [
            ("market_data", "市場データ根拠", [
                "公的統計や一次情報で市場規模を提示",
                "TAM/SAM/SOMの説明がある",
                "ターゲットの支払能力/単価根拠がある",
            ]),
            ("moat_clarity", "競争優位の明確性", [
                "競合比較表（価格/提供範囲/差別化）がある",
                "参入障壁（ノウハウ/契約/ネットワーク等）が説明されている",
                "継続優位（模倣困難性）を説明できる",
            ]),
        ]
    elif fund_mode == "grant":
        blocks += [
            ("esg_fit", "ESG/社会還元適合性", [
                "政策目的/GX・DX/地域貢献などと明確に接続",
                "雇用創出/人材育成の成果指標がある",
                "継続性（3年後の状態）を説明できる",
            ]),
            ("brand_trust", "ブランド信頼性", [
                "自治体/団体/企業などの連携・推薦がある",
                "実施体制と責任者が明確",
                "過去実績/継続運用の証拠がある",
            ]),
            ("market_data", "市場データ根拠", [
                "社会課題の規模・対象人口の根拠がある",
                "対象地域/産業の統計がある",
                "費用対効果（補助の意義）を説明できる",
            ]),
        ]
    elif fund_mode == "crowdfund":
        blocks += [
            ("brand_trust", "ブランド信頼性", [
                "顔が見える（代表者/チーム/活動歴）",
                "第三者の推薦/メディア掲載/受賞など",
                "炎上リスク対策（透明性/返金対応等）がある",
            ]),
            ("moat_clarity", "競争優位の明確性", [
                "なぜ今あなたがやるのかが明確",
                "代替品と比較して選ばれる理由が明確",
                "支援後の継続優位（コミュニティ等）がある",
            ]),
            ("market_data", "市場データ根拠（軽め）", [
                "支援者ターゲットの規模感を説明できる",
                "類似プロジェクトの参考データがある",
                "価格/リターンの妥当性が説明できる",
            ]),
        ]
    else:  # angel
        blocks += [
            ("moat_clarity", "競争優位の明確性（Moat）", [
                "模倣困難性（技術/データ/契約/ネットワーク）の説明",
                "勝ち筋（ポジショニング）が明確",
                "将来の防衛戦略がある",
            ]),
            ("market_data", "市場データ根拠（TAM）", [
                "TAM/SAM/SOMがある（投資家向け）",
                "市場成長率やドライバーが示されている",
                "勝ち筋に対する市場の歪みが説明されている",
            ]),
        ]

    # --- PM additions (general) ---
    blocks += [
        ("schedule_quality", "実行スケジュール妥当性", [
            "マイルストーンが月次で切られている",
            "依存関係（何が終わらないと次へ進めない）が明確",
            "遅延時の代替手段がある",
        ]),
        ("supply_stability", "供給安定性", [
            "仕入/外注/在庫のボトルネックが洗い出されている",
            "代替供給先がある",
            "品質/納期の管理方法がある",
        ]),
    ]

    overrides = {}
    for key, title, items in blocks:
        with st.expander(title, expanded=False):
            yes = 0
            for it in items:
                if st.checkbox(it, key=f"mode:{fund_mode}:{key}:{it}"):
                    yes += 1
            overrides[key] = round(yes/len(items)*100, 0)
            st.write(f"→ 自動スコア：{overrides[key]:.0f} / 100")
    return overrides
def manual_number_ui() -> dict:
    st.subheader("手動採点（0〜100で直接入力）")
    cols = st.columns(3)
    fields = [
        ("numeric_1","数値整合｜P/L整合"),("numeric_2","数値整合｜投資回収"),("numeric_3","数値整合｜資金繰り"),
        ("pm_1","PM｜人的実行力"),("pm_2","PM｜固定費管理"),("pm_3","PM｜KPI管理"),
        ("pr_1","PR｜顧客具体性"),("pr_2","PR｜チャネル確度"),("pr_3","PR｜実績・証拠"),
    ]
    overrides={}
    for i,(k,label) in enumerate(fields):
        with cols[i%3]:
            overrides[k]=st.slider(label,0,100,0,1)
    return overrides

def improvement_todos(scores: dict, metrics: dict) -> list[str]:
    cat_scores = {
        "融資評価": scores["category"]["loan"],
        "数値整合": scores["category"]["numeric"],
        "PM": scores["category"]["pm"],
        "PR": scores["category"]["pr"],
    }
    weakest = min(cat_scores, key=cat_scores.get)
    todos = []
    if weakest == "融資評価":
        if metrics["dscr"] < 1.2:
            todos.append("DSCRを1.2以上に：固定費削減・粗利改善・返済条件見直し（返済期間延長等）")
        if metrics["equity_ratio"] < 0.2:
            todos.append("自己資金比率を20%へ：自己資金追加・投資額圧縮・補助金/助成金の併用")
        if metrics["runway_months"] < 6:
            todos.append("固定費耐久6ヶ月へ：初期固定費の変動費化・段階投入")
        if metrics["conservative_black"] == 0:
            todos.append("保守売上でも黒字へ：原価/外注の再設計＋価格根拠の補強")
    elif weakest == "数値整合":
        todos += [
            "P/Lの整合（売上→粗利→費用→利益）を1枚で説明可能にする",
            "投資回収（回収期間/ROI）と資金繰り（月次）を整合させる",
            "返済計画（元金・利息）を月次CFに落として“返せる”を証明",
        ]
    elif weakest == "PM":
        todos += [
            "体制（役割・採用時期・外注範囲）を月次計画に反映",
            "KPIを週次/日次に分解し管理方法を明記",
            "運用フロー（見積→受注→納品→請求→回収）を標準化",
        ]
    else:
        todos += [
            "顧客を具体化（誰が/何に困り/なぜ払う）を1枚で提示",
            "獲得チャネルの確度を証明（数値/提携/紹介元）",
            "証拠を増やす（テスト販売、予約、LOI、紹介状）",
        ]
    return todos[:3]

inputs = None
excel_overrides = {}
evidences = []

if input_mode == "Excelテンプレをアップロード":
    st.subheader("Excelテンプレをアップロード")
    up = st.file_uploader("テンプレ（v5推奨 / v4も可）で入力し、アップロードしてください", type=["xlsx"])
    if up:
        inputs = read_inputs_from_excel(up)
        excel_mode, excel_seven_s = read_mode_and_7s_from_excel(up)
        excel_overrides = read_checklist_scores_from_excel(up)
        if excel_mode in ("bank","grant","crowdfund","angel"):
            fund_mode = excel_mode
            st.sidebar.info(f"Excelモード: {excel_mode}")
        if excel_seven_s and prefer_excel_7s:
            for k,v in excel_seven_s.items():
                if k in seven_s:
                    seven_s[k]=int(v)
            st.sidebar.success("Excelの7Sを反映しました")
        evidences = read_evidences_from_excel(up)
else:
    inputs = render_inputs_form()

manual_overrides = {}
if manual_mode == "チェックリスト（推奨）":
    manual_overrides = checklist_ui()
    # v12: モード別に追加チェック（payback/月次CF/ESG/ブランド等）
    manual_overrides.update(mode_specific_checklist_ui(fund_mode))
else:
    manual_overrides = manual_number_ui()



# Excelのチェックリスト由来スコアの扱い：
# - 「Excelのチェックリスト結果を優先」をONにした場合のみ、Excel側を優先します。
# - それ以外は、アプリ側（チェックリストUI/手動入力）を優先します。
if input_mode == "Excelテンプレをアップロード" and prefer_excel_checklist:
    for k, v in excel_overrides.items():
        # Excel側が0の場合は上書きしない（未計算/未記入の可能性があるため）
        if v is not None and float(v) > 0:
            manual_overrides[k] = float(v)
# ---- v11: manual_overrides → mode_scoring 用キーへマッピング ----
manual_scores = {}
manual_scores["monthly_cf"] = float(manual_overrides.get("numeric_3", 0) or 0)
manual_scores["payback"] = float(manual_overrides.get("numeric_2", 0) or 0)
manual_scores["execution_power"] = float(manual_overrides.get("pm_1", 0) or 0)
manual_scores["fixed_cost_control"] = float(manual_overrides.get("pm_2", 0) or 0)
manual_scores["kpi_management"] = float(manual_overrides.get("pm_3", 0) or 0)
manual_scores["schedule_quality"] = float(manual_overrides.get("pm_3", 0) or 0)
manual_scores["supply_stability"] = float(manual_overrides.get("pm_2", 0) or 0)
manual_scores["customer_specificity"] = float(manual_overrides.get("pr_1", 0) or 0)
manual_scores["channel_certainty"] = float(manual_overrides.get("pr_2", 0) or 0)
manual_scores["evidence"] = float(manual_overrides.get("pr_3", 0) or 0)
manual_scores["market_data"] = 0.0
manual_scores["moat_clarity"] = 0.0
manual_scores["brand_trust"] = 0.0
manual_scores["esg_fit"] = 0.0

if inputs:
    metrics = compute_metrics_from_inputs(inputs)
    # 逆算提案（売上ショック -20% / -30%）を常に計算（PDFでも使用）
    rec20 = reverse_actions_for_target({"inputs": inputs}, shock=0.8, target_dscr=1.2)
    rec30 = reverse_actions_for_target({"inputs": inputs}, shock=0.7, target_dscr=1.2)
    reverse_recs = [
        {**rec20, 'label': '売上-20%（目標DSCR1.2）'},
        {**rec30, 'label': '売上-30%（目標DSCR1.2）'},
    ]
    scores = score_all(metrics, manual_overrides=manual_overrides)
    # ---- v11: 4モード×7S翻訳（Base/補正後） ----
    inp_num = InputNumbers(
        sales_plan=float(inputs.get('sales_plan', 0) or 0),
        gross_margin=float(inputs.get('gross_margin', 0.5) or 0.5),
        var_rate=float(inputs.get('var_rate', 0.2) or 0.2),
        fixed_monthly=float(inputs.get('fixed_monthly', 0) or 0),
        depreciation=float(inputs.get('depreciation', 0) or 0),
        pbt=float(inputs.get('pbt', 0) or 0),
        interest=float(inputs.get('interest', 0) or 0),
        principal=float(inputs.get('principal', 0) or 0),
        equity=float(inputs.get('equity', 0) or 0),
        total_fund=float(inputs.get('total_fund', 0) or 0),
        cash=float(inputs.get('cash', 0) or 0),
    )
    mode_result = compute_mode_total(fund_mode, inp_num, manual_scores=manual_scores, seven_s_scores_1to5=seven_s)
    level, taxonomy = level_and_taxonomy(scores["total"], attendance=1.0)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("総合点", f'{scores["total"]:.1f} / 100')
    c2.metric("評価", level)
    c3.metric("タキソノミー", taxonomy)
    c4.metric("DSCR", f'{metrics["dscr"]:.2f}')

    st.markdown("---")
    st.subheader("資金調達モード別スコア（v11｜7S×金融翻訳）")
    st.caption(f"モード：{mode_result['mode']}（判断：{mode_result['primary_question']}）")
    b = mode_result["base"]
    t = mode_result["translated"]
    colA, colB = st.columns(2)
    with colA:
        st.markdown("**Base（入力そのまま）**")
        st.metric("総合点", f"{b['total']:.1f} / 100")
        st.write({"7S": round(b["seven_s_points"],1), "Finance": round(b["finance_points"],1), "PM": round(b["pm_points"],1), "PR": round(b["pr_points"],1)})
        st.write({"DSCR": round(b["finance_metrics"]["dscr"],2), "自己資金比率": round(b["finance_metrics"]["equity_ratio"],3), "固定費耐久(月)": round(b["finance_metrics"]["runway_months"],2)})
    with colB:
        st.markdown("**7S補正後（金融翻訳）**")
        st.metric("総合点", f"{t['total']:.1f} / 100")
        st.write({"7S": round(t["seven_s_points"],1), "Finance": round(t["finance_points"],1), "PM": round(t["pm_points"],1), "PR": round(t["pr_points"],1)})
        fm = t["finance_metrics"]
        st.write({"補正ショック率": fm.get("shock_rate_translated"), "固定費倍率": fm.get("fixed_mult_translated"), "粗利補正": fm.get("gross_adj_translated"), "補正ショックDSCR": round(fm.get("dscr_shock_translated",0),2)})

    st.subheader("カテゴリ別スコア")
    df_cat = pd.DataFrame([scores["category"]]).rename(columns={
        "loan":"融資評価(40)",
        "numeric":"数値整合(25)",
        "pm":"PM(20)",
        "pr":"PR(15)"
    })
    st.dataframe(df_cat, use_container_width=True)

    st.subheader("主要指標")
    df_met = pd.DataFrame([{
        "DSCR": metrics["dscr"],
        "自己資金比率": metrics["equity_ratio"],
        "固定費耐久(月)": metrics["runway_months"],
        "保守黒字(0/1)": metrics["conservative_black"],
    }])
    st.dataframe(df_met, use_container_width=True)

    st.subheader("改善ToDo（優先3つ）")
    todos = improvement_todos(scores, metrics)
    for t in todos:
        st.write("•", t)

    if make_pdf:
        reverse_recs = [
            {**rec20, 'label': '売上-20%（目標DSCR1.2）'},
            {**rec30, 'label': '売上-30%（目標DSCR1.2）'},
        ]
        pdf_bytes = build_pdf_report(inputs, metrics, scores, level, taxonomy, todos, evidences=evidences, reverse_recs=reverse_recs)
        st.download_button("PDFレポートをダウンロード", data=pdf_bytes, file_name="融資通過_スコアリングレポート.pdf", mime="application/pdf")
else:
    st.info("左の入力方法を選び、数値を入力またはExcelをアップロードしてください。")
