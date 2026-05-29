# Final Project Checklist: RavenStack SaaS Analytics

Use this before pushing to GitHub or updating your resume.

---

## Files Verified

- [x] `README.md` - complete, SQL/Python/Excel only, real numbers throughout
- [x] `requirements.txt` - pandas, numpy, openpyxl
- [x] `.gitignore` - covers __pycache__, .DS_Store, .venv, .claude/, lock files
- [x] `resume_bullets.md` - all numbers filled from actual script output
- [x] `docs/qa_checks.md` - FK checks, MRR validation, health score formula, disengagement rules, cohort inflation noted
- [x] `data/raw/` - 5 source CSVs present and untouched
- [x] `sql/` - 5 SQL scripts present (01 schema, 02 MRR, 03 churn, 04 cohort, 05 health)
- [x] `python/` - 4 Python scripts present and tested

---

## Scripts Run (all confirmed working)

- [x] `python python/01_clean_and_profile_data.py` - 8/8 validation checks pass
- [x] `python python/02_generate_analytics_outputs.py` - 5 CSVs generated, waterfall reconciles to $0.00
- [x] `python python/03_telemetry_disengagement_pipeline.py` - 390 active accounts classified
- [x] `python python/04_generate_excel_workbook.py` - 152 KB workbook, 7 sheets

---

## Outputs Generated

- [x] `data/processed/mrr_waterfall.csv` - 24 rows (Jan 2023 to Dec 2024)
- [x] `data/processed/churn_summary.csv` - 600 rows
- [x] `data/processed/cohort_retention.csv` - 300 rows
- [x] `data/processed/customer_health_scores.csv` - 390 rows
- [x] `data/processed/disengagement_alerts.csv` - 390 rows
- [x] `data/processed/executive_kpis.csv` - 17 rows
- [x] `excel/saas_churn_analysis.xlsx` - 152 KB, 7 sheets

---

## README Complete

- [x] Project title and executive summary
- [x] Business problem
- [x] Stakeholder audience table
- [x] Dataset overview with real row counts
- [x] Tools used (SQL, Python, Excel only)
- [x] Project architecture diagram
- [x] Folder structure
- [x] Technical workflow with data quality fix summary
- [x] Key metrics table (Dec 2024 actuals)
- [x] Key insights (5 findings with real numbers)
- [x] Business recommendations table
- [x] Excel workbook section
- [x] Reproduction instructions with expected outputs
- [x] Interview talking points (5 questions with full answers)
- [x] Screenshots placeholders
- [x] Limitations section

---

## Excel Workbook Complete

- [x] Executive Summary (17 KPI tiles)
- [x] Monthly MRR (24 rows, NRR colour scale, totals row)
- [x] Churn Summary (600 rows, colour-coded reason codes)
- [x] Cohort Retention (pivot matrix and heatmap)
- [x] Customer Health Scores (390 rows, tier colour coding)
- [x] Disengagement Alerts (sorted by severity then MRR)
- [x] Formula Examples (9 formulas)

---

## Optional: Screenshots

- [ ] Take screenshots of each Excel sheet
- [ ] Save to `screenshots/` with the names listed in the README
- [ ] Update README Screenshots section with actual image paths

---

## Resume Update Steps

1. Open `resume_bullets.md` - all bullets are ready to copy.
2. Pick 3-5 bullets for the role you are applying for.
3. For analytics/data analyst roles: use the first section.
4. For CS/RevOps roles: use the Customer Success section.
5. Copy the LinkedIn Project Blurb to your LinkedIn Featured or Projects section.
6. Add the GitHub repo URL to your resume under Projects.

---

## Limitations to Know for Interviews

- Cohort retention rates are inflated (open subscription quirk). Frame it as "structural demonstration" if asked.
- Health score weights are heuristic, not validated against churn outcomes. Frame as "explainable rule-based scoring."
- Disengagement thresholds are analytically set, not data-derived. Say "would tune against observed time-to-churn in production."

---

*Last updated: 2026-05-29*
