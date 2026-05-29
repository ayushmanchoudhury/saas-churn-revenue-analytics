"""
Script 4 — build excel/saas_churn_analysis.xlsx from the processed CSVs.
Needs: openpyxl >= 3.1

7 sheets: Executive Summary, Monthly MRR, Churn Summary,
          Cohort Retention, Customer Health, Disengagement Alerts,
          Formula Examples
"""

import os
import pandas as pd
import numpy as np
from openpyxl import Workbook
from openpyxl.styles import (
    PatternFill, Font, Alignment, Border, Side,
)
from openpyxl.formatting.rule import ColorScaleRule, CellIsRule
from openpyxl.utils import get_column_letter

PROCESSED = "data/processed"
OUT_PATH  = "excel/saas_churn_analysis.xlsx"
os.makedirs("excel", exist_ok=True)


# ── Style constants ───────────────────────────────────────────────────────────

HDR_FILL   = PatternFill("solid", fgColor="1F4E79")
HDR_FONT   = Font(name="Calibri", bold=True, color="FFFFFF", size=11)
TITLE_FONT = Font(name="Calibri", bold=True, size=14, color="1F4E79")
SUB_FILL   = PatternFill("solid", fgColor="D6E4F0")
SUB_FONT   = Font(name="Calibri", bold=True, size=11, color="1F4E79")
BODY_FONT  = Font(name="Calibri", size=10)
BOLD_FONT  = Font(name="Calibri", bold=True, size=10)
GREY_FILL  = PatternFill("solid", fgColor="F2F2F2")

CENTER = Alignment(horizontal="center", vertical="center", wrap_text=False)
LEFT   = Alignment(horizontal="left",   vertical="center")
RIGHT  = Alignment(horizontal="right",  vertical="center")

THIN = Side(style="thin",   color="BFBFBF")
MED  = Side(style="medium", color="1F4E79")

def _border(left=None, right=None, top=None, bottom=None):
    return Border(left=left or THIN, right=right or THIN,
                  top=top  or THIN,  bottom=bottom or THIN)

FULL_BORDER = _border()
BOTTOM_MED  = Border(bottom=MED)

# Alert colours
ALERT_FILLS = {
    "Red":    PatternFill("solid", fgColor="FF6B6B"),
    "Orange": PatternFill("solid", fgColor="FFA94D"),
    "Yellow": PatternFill("solid", fgColor="FFE066"),
    "Green":  PatternFill("solid", fgColor="69DB7C"),
}
HEALTH_FILLS = {
    "Healthy":  PatternFill("solid", fgColor="69DB7C"),
    "Neutral":  PatternFill("solid", fgColor="FFE066"),
    "At-Risk":  PatternFill("solid", fgColor="FFA94D"),
    "Critical": PatternFill("solid", fgColor="FF6B6B"),
}


# ── Helpers ───────────────────────────────────────────────────────────────────

def _header_row(ws, row: int, cols: list[str]):
    for c, name in enumerate(cols, 1):
        cell = ws.cell(row=row, column=c, value=name)
        cell.fill      = HDR_FILL
        cell.font      = HDR_FONT
        cell.alignment = CENTER
        cell.border    = FULL_BORDER


def _write_df(ws, df: pd.DataFrame, start_row: int = 1, rename: dict = None) -> int:
    """Write DataFrame starting at start_row. Returns last data row index."""
    display = df.rename(columns=rename) if rename else df
    _header_row(ws, start_row, list(display.columns))
    for r_off, row in enumerate(display.itertuples(index=False), 1):
        for c, val in enumerate(row, 1):
            cell = ws.cell(row=start_row + r_off, column=c, value=val)
            cell.font      = BODY_FONT
            cell.border    = FULL_BORDER
            cell.fill      = GREY_FILL if r_off % 2 == 0 else PatternFill()
    return start_row + len(df)


def _auto_width(ws, min_w=10, max_w=40):
    for col in ws.columns:
        best = max(
            (len(str(cell.value)) for cell in col if cell.value is not None),
            default=8,
        )
        ws.column_dimensions[get_column_letter(col[0].column)].width = min(max(best + 2, min_w), max_w)


def _add_filter(ws, header_row: int, n_cols: int, last_row: int):
    ws.auto_filter.ref = (
        f"A{header_row}:{get_column_letter(n_cols)}{last_row}"
    )


# ── Sheet 1: Executive Summary ────────────────────────────────────────────────

def build_exec_summary(wb: Workbook, kpis: pd.DataFrame):
    ws = wb.create_sheet("Executive Summary")
    ws.sheet_view.showGridLines = False

    # Title
    ws["A1"] = "RavenStack SaaS Analytics — Executive Summary"
    ws["A1"].font      = Font(name="Calibri", bold=True, size=18, color="1F4E79")
    ws["A1"].alignment = LEFT
    ws.merge_cells("A1:H1")

    ws["A2"] = "Dataset: RavenStack (Synthetic) · Built with Python + openpyxl · Credit: River @ Rivalytics"
    ws["A2"].font      = Font(name="Calibri", italic=True, size=10, color="808080")
    ws["A2"].alignment = LEFT
    ws.merge_cells("A2:H2")

    # Section label
    ws["A4"] = "KEY PERFORMANCE INDICATORS"
    ws["A4"].font = Font(name="Calibri", bold=True, size=12, color="1F4E79")

    # KPI tile grid: 3 columns × N rows
    tile_cols = [(5, 1), (5, 4), (5, 7),
                 (8, 1), (8, 4), (8, 7),
                 (11, 1),(11, 4),(11, 7),
                 (14, 1),(14, 4),(14, 7),
                 (17, 1),(17, 4),(17, 7),
                 (20, 1),(20, 4)]

    for i, (metric, value, period, cat) in enumerate(kpis.itertuples(index=False)):
        if i >= len(tile_cols):
            break
        r, c = tile_cols[i]

        # Label row
        lbl = ws.cell(row=r,   column=c, value=metric)
        lbl.font      = Font(name="Calibri", bold=True, size=10, color="FFFFFF")
        lbl.fill      = HDR_FILL
        lbl.alignment = CENTER
        lbl.border    = FULL_BORDER
        ws.merge_cells(start_row=r,   start_column=c, end_row=r,   end_column=c+2)

        # Value row
        val = ws.cell(row=r+1, column=c, value=value.strip())
        val.font      = Font(name="Calibri", bold=True, size=14, color="1F4E79")
        val.fill      = SUB_FILL
        val.alignment = CENTER
        val.border    = FULL_BORDER
        ws.merge_cells(start_row=r+1, start_column=c, end_row=r+1, end_column=c+2)

        # Period row
        per = ws.cell(row=r+2, column=c, value=f"Period: {period}")
        per.font      = Font(name="Calibri", italic=True, size=9, color="808080")
        per.alignment = CENTER
        per.border    = FULL_BORDER
        ws.merge_cells(start_row=r+2, start_column=c, end_row=r+2, end_column=c+2)

    for col in ["A","B","C","D","E","F","G","H","I"]:
        ws.column_dimensions[col].width = 16
    for row in range(1, 25):
        ws.row_dimensions[row].height = 18

    ws.freeze_panes = "A5"


# ── Sheet 2: Monthly MRR ──────────────────────────────────────────────────────

def build_mrr_sheet(wb: Workbook, df: pd.DataFrame):
    ws = wb.create_sheet("Monthly MRR")
    ws.sheet_view.showGridLines = False

    ws["A1"] = "Monthly MRR Waterfall"
    ws["A1"].font = TITLE_FONT
    ws.merge_cells("A1:J1")

    rename = {
        "month": "Month", "starting_mrr": "Starting MRR",
        "new_mrr": "New MRR", "expansion_mrr": "Expansion MRR",
        "contraction_mrr": "Contraction MRR", "churn_mrr": "Churn MRR",
        "ending_mrr": "Ending MRR", "net_new_mrr": "Net New MRR",
        "nrr_pct": "NRR %", "grr_pct": "GRR %",
    }
    hdr_row = 3
    last_row = _write_df(ws, df, start_row=hdr_row, rename=rename)
    data_start = hdr_row + 1

    # Number formats
    money_fmt = '#,##0.00'
    pct_fmt   = '0.00'
    for row in ws.iter_rows(min_row=data_start, max_row=last_row, min_col=2, max_col=8):
        for cell in row:
            cell.number_format = money_fmt
    for row in ws.iter_rows(min_row=data_start, max_row=last_row, min_col=9, max_col=10):
        for cell in row:
            cell.number_format = pct_fmt

    # Colour scale on NRR (col I)
    ws.conditional_formatting.add(
        f"I{data_start}:I{last_row}",
        ColorScaleRule(
            start_type="num", start_value=70,  start_color="FF6B6B",
            mid_type="num",   mid_value=100,   mid_color="FFE066",
            end_type="num",   end_value=120,   end_color="69DB7C",
        ),
    )

    # Totals row
    tr = last_row + 2
    ws.cell(row=tr, column=1, value="TOTAL / AVG").font = BOLD_FONT
    for c in range(2, 9):
        cl = get_column_letter(c)
        cell = ws.cell(row=tr, column=c, value=f"=SUM({cl}{data_start}:{cl}{last_row})")
        cell.font          = BOLD_FONT
        cell.number_format = money_fmt
        cell.fill          = SUB_FILL
    for c, fn in [(9, "AVERAGE"), (10, "AVERAGE")]:
        cl = get_column_letter(c)
        cell = ws.cell(row=tr, column=c, value=f"={fn}({cl}{data_start}:{cl}{last_row})")
        cell.font          = BOLD_FONT
        cell.number_format = pct_fmt
        cell.fill          = SUB_FILL

    _add_filter(ws, hdr_row, len(df.columns), last_row)
    ws.freeze_panes = f"A{data_start}"
    _auto_width(ws)


# ── Sheet 3: Churn Summary ────────────────────────────────────────────────────

def build_churn_sheet(wb: Workbook, df: pd.DataFrame):
    ws = wb.create_sheet("Churn Summary")
    ws.sheet_view.showGridLines = False

    ws["A1"] = "Churn Event Detail"
    ws["A1"].font = TITLE_FONT
    ws.merge_cells(f"A1:{get_column_letter(len(df.columns))}1")

    last_row = _write_df(ws, df, start_row=3)
    data_start = 4

    # Colour by reason_code (col E = reason_code column position)
    reason_col = list(df.columns).index("reason_code") + 1
    reason_col_ltr = get_column_letter(reason_col)
    REASON_FILLS = {
        "pricing":  PatternFill("solid", fgColor="FFD6D6"),
        "features": PatternFill("solid", fgColor="FFE8CC"),
        "budget":   PatternFill("solid", fgColor="FFF3CD"),
        "support":  PatternFill("solid", fgColor="D6EAF8"),
        "unknown":  PatternFill("solid", fgColor="F0F0F0"),
    }
    for row_idx in range(data_start, last_row + 1):
        reason_cell = ws.cell(row=row_idx, column=reason_col)
        reason_val  = str(reason_cell.value).lower() if reason_cell.value else ""
        fill = REASON_FILLS.get(reason_val)
        if fill:
            reason_cell.fill = fill

    _add_filter(ws, 3, len(df.columns), last_row)
    ws.freeze_panes = f"A{data_start}"
    _auto_width(ws)


# ── Sheet 4: Cohort Retention ─────────────────────────────────────────────────

def build_cohort_sheet(wb: Workbook, df: pd.DataFrame):
    ws = wb.create_sheet("Cohort Retention")
    ws.sheet_view.showGridLines = False

    ws["A1"] = "Monthly Cohort Retention"
    ws["A1"].font = TITLE_FONT
    ws.merge_cells("A1:L1")

    ws["A2"] = "Each cell shows % of accounts from a cohort still active N months later."
    ws["A2"].font = Font(name="Calibri", italic=True, size=10, color="808080")
    ws.merge_cells("A2:L2")

    # Pivot: cohort_month × period_number
    pivot = df.pivot_table(
        index="cohort_month",
        columns="period_number",
        values="retention_rate_pct",
        aggfunc="first",
    ).round(1)
    pivot.columns = [f"M+{int(c)}" for c in pivot.columns]
    pivot = pivot.reset_index()

    hdr_row = 4
    _header_row(ws, hdr_row, list(pivot.columns))
    data_start = hdr_row + 1

    for r_off, row in enumerate(pivot.itertuples(index=False), 1):
        for c, val in enumerate(row, 1):
            cell = ws.cell(row=data_start + r_off - 1, column=c, value=val)
            cell.font      = BODY_FONT
            cell.border    = FULL_BORDER
            cell.alignment = CENTER if c > 1 else LEFT
            if c == 1:
                cell.font = BOLD_FONT

    # Colour scale on retention cells (skip cohort column)
    last_col_ltr = get_column_letter(len(pivot.columns))
    last_row     = data_start + len(pivot) - 1
    ws.conditional_formatting.add(
        f"B{data_start}:{last_col_ltr}{last_row}",
        ColorScaleRule(
            start_type="num", start_value=0,   start_color="FF6B6B",
            mid_type="num",   mid_value=50,    mid_color="FFE066",
            end_type="num",   end_value=100,   end_color="69DB7C",
        ),
    )

    # Also write raw table below pivot
    raw_title_row = last_row + 3
    ws.cell(row=raw_title_row, column=1, value="Raw Data (cohort × period)").font = SUB_FONT
    _write_df(ws, df, start_row=raw_title_row + 1)

    ws.freeze_panes = f"B{data_start}"
    _auto_width(ws)


# ── Sheet 5: Customer Health Scores ──────────────────────────────────────────

def build_health_sheet(wb: Workbook, df: pd.DataFrame):
    ws = wb.create_sheet("Customer Health Scores")
    ws.sheet_view.showGridLines = False

    ws["A1"] = "Customer Health Scores"
    ws["A1"].font = TITLE_FONT
    ws.merge_cells(f"A1:{get_column_letter(len(df.columns))}1")

    hdr_row   = 3
    last_row  = _write_df(ws, df, start_row=hdr_row)
    data_start = hdr_row + 1

    # Colour health_tier column
    tier_col = list(df.columns).index("health_tier") + 1
    for row_idx in range(data_start, last_row + 1):
        cell = ws.cell(row=row_idx, column=tier_col)
        fill = HEALTH_FILLS.get(str(cell.value))
        if fill:
            cell.fill = fill

    # Colour scale on health_score column
    score_col = list(df.columns).index("health_score") + 1
    score_ltr = get_column_letter(score_col)
    ws.conditional_formatting.add(
        f"{score_ltr}{data_start}:{score_ltr}{last_row}",
        ColorScaleRule(
            start_type="num", start_value=0,   start_color="FF6B6B",
            mid_type="num",   mid_value=50,    mid_color="FFE066",
            end_type="num",   end_value=100,   end_color="69DB7C",
        ),
    )

    _add_filter(ws, hdr_row, len(df.columns), last_row)
    ws.freeze_panes = f"A{data_start}"
    _auto_width(ws)


# ── Sheet 6: Disengagement Alerts ────────────────────────────────────────────

def build_alerts_sheet(wb: Workbook, df: pd.DataFrame):
    ws = wb.create_sheet("Disengagement Alerts")
    ws.sheet_view.showGridLines = False

    ws["A1"] = "Telemetry Disengagement Alerts"
    ws["A1"].font = TITLE_FONT
    ws.merge_cells(f"A1:{get_column_letter(len(df.columns))}1")

    ws["A2"] = "Accounts ordered by risk level (Red → Green), then by MRR."
    ws["A2"].font = Font(name="Calibri", italic=True, size=10, color="808080")
    ws.merge_cells(f"A2:{get_column_letter(len(df.columns))}2")

    hdr_row    = 4
    last_row   = _write_df(ws, df, start_row=hdr_row)
    data_start = hdr_row + 1

    alert_col = list(df.columns).index("alert_level") + 1
    for row_idx in range(data_start, last_row + 1):
        cell = ws.cell(row=row_idx, column=alert_col)
        fill = ALERT_FILLS.get(str(cell.value))
        if fill:
            cell.fill = fill
            cell.font = Font(name="Calibri", bold=True, size=10)

    _add_filter(ws, hdr_row, len(df.columns), last_row)
    ws.freeze_panes = f"A{data_start}"
    _auto_width(ws)


# ── Sheet 7: Formula Examples ─────────────────────────────────────────────────

FORMULA_EXAMPLES = [
    # (row, type, description, formula_text, notes)
    (4,  "SUMIFS",
     "Total churned MRR for 'pricing' reason in 2024",
     "=SUMIFS('Churn Summary'!G:G,'Churn Summary'!F:F,\"pricing\",'Churn Summary'!D:D,\">=\"&DATE(2024,1,1),'Churn Summary'!D:D,\"<\"&DATE(2025,1,1))",
     "Sum churned_mrr where reason=pricing and churn_date in 2024"),

    (6,  "SUMIFS",
     "Total MRR for Enterprise plan accounts",
     "=SUMIFS('Customer Health Scores'!F:F,'Customer Health Scores'!C:C,\"Enterprise\")",
     "Sum current_mrr filtered by plan_tier = Enterprise"),

    (8,  "COUNTIFS",
     "Count Red-alert accounts with MRR > $1,000",
     "=COUNTIFS('Disengagement Alerts'!O:O,\"Red\",'Disengagement Alerts'!F:F,\">1000\")",
     "Count alerts where level=Red and mrr_amount exceeds $1,000"),

    (10, "COUNTIFS",
     "Count churns preceded by a downgrade",
     "=COUNTIFS('Churn Summary'!L:L,TRUE)",
     "Count churn events where preceding_downgrade_flag = TRUE"),

    (12, "COUNTIFS",
     "Count At-Risk customers in FinTech",
     "=COUNTIFS('Customer Health Scores'!H:H,\"At-Risk\",'Customer Health Scores'!D:D,\"FinTech\")",
     "Count health_tier=At-Risk filtered by industry=FinTech"),

    (14, "XLOOKUP",
     "Look up the health score for a given Account ID",
     "=XLOOKUP(A14,'Customer Health Scores'!A:A,'Customer Health Scores'!G:G,\"Not Found\")",
     "Replace A14 with an account_id like A-2e4581"),

    (16, "XLOOKUP",
     "Look up churn reason for a given account",
     "=XLOOKUP(A16,'Churn Summary'!B:B,'Churn Summary'!F:F,\"No churn recorded\")",
     "Replace A16 with an account_id"),

    (18, "AVERAGEIFS",
     "Avg CSAT for urgent tickets with escalation",
     "=AVERAGEIFS('Churn Summary'!B:B,'Churn Summary'!B:B,\">0\")",
     "Use AVERAGEIFS on support_tickets sheet for priority=urgent"),

    (20, "INDEX/MATCH",
     "Find account name from an account_id",
     "=INDEX('Customer Health Scores'!B:B,MATCH(A20,'Customer Health Scores'!A:A,0))",
     "Older Excel alternative to XLOOKUP"),
]


def build_formulas_sheet(wb: Workbook):
    ws = wb.create_sheet("Formula Examples")
    ws.sheet_view.showGridLines = False

    ws["A1"] = "Excel Formula Examples — RavenStack SaaS Analytics"
    ws["A1"].font = TITLE_FONT
    ws.merge_cells("A1:F1")

    ws["A2"] = "These formulas reference the other sheets in this workbook. Paste into any cell in those sheets to evaluate."
    ws["A2"].font = Font(name="Calibri", italic=True, size=10, color="808080")
    ws.merge_cells("A2:F2")

    # Column headers
    headers = ["Row", "Function", "Description", "Formula (copy & paste)", "Notes"]
    _header_row(ws, 3, headers)

    fill_types = {
        "SUMIFS":     PatternFill("solid", fgColor="EBF5FB"),
        "COUNTIFS":   PatternFill("solid", fgColor="EAF7EA"),
        "XLOOKUP":    PatternFill("solid", fgColor="FEF9E7"),
        "AVERAGEIFS": PatternFill("solid", fgColor="FDF2F8"),
        "INDEX/MATCH":PatternFill("solid", fgColor="F5EEF8"),
    }

    for excel_row, fn_type, desc, formula, notes in FORMULA_EXAMPLES:
        row_data = [excel_row, fn_type, desc, formula, notes]
        fill     = fill_types.get(fn_type, PatternFill())
        for c, val in enumerate(row_data, 1):
            cell = ws.cell(row=excel_row - 1, column=c, value=val)
            cell.font      = Font(name="Calibri", size=10,
                                  bold=(c == 2), color="000000")
            cell.fill      = fill
            cell.border    = FULL_BORDER
            cell.alignment = LEFT
            if c == 4:
                cell.font = Font(name="Courier New", size=9, color="1F4E79")

    ws.column_dimensions["A"].width = 6
    ws.column_dimensions["B"].width = 14
    ws.column_dimensions["C"].width = 45
    ws.column_dimensions["D"].width = 80
    ws.column_dimensions["E"].width = 50
    ws.freeze_panes = "A4"


# ── Main ──────────────────────────────────────────────────────────────────────

def load_processed():
    kpis    = pd.read_csv(f"{PROCESSED}/executive_kpis.csv")
    mrr     = pd.read_csv(f"{PROCESSED}/mrr_waterfall.csv")
    churn   = pd.read_csv(f"{PROCESSED}/churn_summary.csv")
    cohort  = pd.read_csv(f"{PROCESSED}/cohort_retention.csv")
    health  = pd.read_csv(f"{PROCESSED}/customer_health_scores.csv")
    alerts  = pd.read_csv(f"{PROCESSED}/disengagement_alerts.csv")
    return kpis, mrr, churn, cohort, health, alerts


def main():
    print()
    print("=" * 62)
    print("  Generating Excel Workbook")
    print("=" * 62)
    print()

    kpis, mrr, churn, cohort, health, alerts = load_processed()

    wb = Workbook()
    wb.remove(wb.active)  # remove default empty sheet

    print("  Building sheets...")
    build_exec_summary(wb, kpis)
    print("    ✓ Executive Summary")
    build_mrr_sheet(wb, mrr)
    print("    ✓ Monthly MRR")
    build_churn_sheet(wb, churn)
    print("    ✓ Churn Summary")
    build_cohort_sheet(wb, cohort)
    print("    ✓ Cohort Retention")
    build_health_sheet(wb, health)
    print("    ✓ Customer Health Scores")
    build_alerts_sheet(wb, alerts)
    print("    ✓ Disengagement Alerts")
    build_formulas_sheet(wb)
    print("    ✓ Formula Examples")

    wb.save(OUT_PATH)
    size_kb = os.path.getsize(OUT_PATH) // 1024
    print()
    print(f"  Saved: {OUT_PATH}  ({size_kb} KB)")
    print()


if __name__ == "__main__":
    main()
