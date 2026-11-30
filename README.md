# Unit 600 Process Data Program / نرم‌افزار داده‌های فرآیندی واحد ۶۰۰

Software for **reducing energy consumption and increasing production** in
petrochemical **Unit 600**, built bottom-up from real process data.
نرم‌افزار **کاهش مصرف انرژی و افزایش تولید** واحد ۶۰۰ پتروشیمی، بر پایه رویکرد پایین‌به‌بالا و داده‌های واقعی فرآیندی.

---

## Quick start / شروع سریع

**Windows (easiest) / ساده‌ترین راه در ویندوز:**
```bat
run.bat "C:\Users\...\data u600"   &REM ingest + dashboard
run.bat                             &REM dashboard only
```
The batch file creates a virtual environment, installs requirements, asks for
(or takes as argument) the data folder, ingests **both the process data and
the process documents** found there, and opens the dashboard at
http://127.0.0.1:8000.

You can also enter the data folder path directly in the dashboard
("ورود پوشه داده‌ها و اسناد فرآیند" card) — no restart needed.

**Manual / دستی:**
```bash
pip install -r requirements.txt

# 1) ingest a data folder (DCS raw, parquet, Excel, knowledge files)
python -m u600 ingest "C:\Users\...\data u600" --db db\unit600.duckdb

# 2) check the database
python -m u600 status --db db\unit600.duckdb

# 3) equipment log-sheets, anomalies, balances
python -m u600 logsheets --db db\unit600.duckdb --freq 1h
python -m u600 anomalies --db db\unit600.duckdb
python -m u600 balances --db db\unit600.duckdb

# 4) train models (80/20 split, R² / p-value / VIF)
python -m u600 train --target "FIC-60010" --features "TIC-60030,PIC-60012" --db db\unit600.duckdb

# 5) KPIs vs design conditions, energy-vs-production optimum
python -m u600 kpi --db db\unit600.duckdb

# 6) knowledge core search and agent Q&A (no fabricated answers)
python -m u600 kb-search "compressor discharge pressure" --db db\unit600.duckdb
python -m u600 ask "چطور مصرف انرژی واحد را کاهش دهم؟" --db db\unit600.duckdb

# 7) reports (Excel / Word / HTML-PDF-ready)
python -m u600 report --fmt xlsx --db db\unit600.duckdb

# 8) dashboard + REST API
python -m u600 serve            # http://127.0.0.1:8000

# 9) auto-update: watch the folder and refresh the DB (feature 20)
python -m u600 watch "C:\...\data u600" --interval 300 --db db\unit600.duckdb
```

## Covered features / قابلیت‌های پوشش داده‌شده

| # | Feature (EN) | قابلیت (FA) | Where |
|---|--------------|-------------|-------|
| 1 | Scan user data folder → big-data DB | اسکن پوشه داده و ذخیره در پایگاه Big Data | `u600/ingest/scanner.py`, `u600/db/store.py` (DuckDB) |
| 2 | Documents → knowledge core | هسته دانش از اسناد | `u600/ingest/readers.py`, `u600/knowledge.py` |
| 3 | Standardize parquet/Excel/DCS into one table | استانداردسازی داده‌ها به یک جدول یکپارچه | long schema `(timestamp, tag, value, quality, section)` |
| 4 | Forward-compatible schema | جدول رو به جلو (سبک جدول مندلیف) | registry-driven, extensible tag registry |
| 5 | Mass & energy balance checks | کنترل موازنه جرم و انرژی | `u600/balance.py` + `u600/config/balance_config.json` |
| 6 | Auto equipment identification + log-sheets | شناسایی خودکار تجهیزات و ورودی/خروجی | `u600/equipment.py` |
| 7 | Anomaly estimation per operating condition | برآورد داده‌های معیوب به تفکیک شرایط بهره‌برداری | `u600/quality.py` |
| 8 | Clustering & time-series segmentation | خوشه‌بندی و شناسایی سری‌های زمانی | `u600/modeling.py::cluster_regimes`, `segment_time_series` |
| 9 | Modeling methods with R²/P-value/VIF | روش‌های مدل‌سازی با آمار | `u600/modeling.py::ols_statistics`, `train_models` |
| 10 | Bottom-up equipment → unit modeling | مدل‌سازی پایین‌به‌بالا و مرزبندی واحد | `train_bottom_up`, `unit_boundary` |
| 11 | Energy optimization / production increase | بهینه‌سازی مصرف انرژی و افزایش تولید | `u600/kpi.py::energy_production_curve` |
| 12 | Real-time prediction | پیش‌بینی بلادرنگ از داده فرآیند | `predict_realtime`, `/predict` API |
| 13 | Q&A without fabricated answers | پرسش‌وپاسخ بدون پاسخ ساختگی | `KnowledgeCore.answer` (refusal on no-match) |
| 14 | Domain agents + Manager controller | ایجنت‌های تخصصی + ایجنت مدیر | `u600/agents.py` |
| 15 | KPI dashboard vs design | داشبورد KPI مقابل شرایط طراحی | `compute_kpis`, dashboard.html |
| 16 | Energy vs production chart + optimum | نمودار انرژی-تولید و حالت بهینه | `/kpi/energy-production` |
| 17 | Operating regimes → model equations | رژیم‌های بهره‌برداری و تغییر معادلات | `cluster_regimes`, `segment_time_series` |
| 18 | AI chat with memory & rating | چت با حافظه و امتیازدهی پاسخ | `chat_with_memory`, `/ask`, `/chat/history` |
| 19 | Local language = translate/search only | زبان محلی فقط ترجمه/جستجو در هسته دانش | retrieval-only policy in `knowledge.py` |
| 20 | Auto-update DB from folder path | به‌روزرسانی خودکار پایگاه از مسیر داده | `refresh_folder`, `watch_folder` |
| 21 | 80/20 train/test split | آموزش مدل با تقسیم ۸۰/۲۰ | `train_models(test_size=0.2)` |
| 22 | Word/PDF/Excel reports with charts | گزارش‌گیری Word/PDF/Excel | `u600/report.py` |

## Supported input formats / فرمت‌های ورودی پشتیبانی‌شده

Format layout discovered in the `data u600` folder:

1. **Raw DCS tree**: `DCS/<OSS1|OSS2|OSS3>/<TAG>/<D|S|W|H><stamp>.xls(x)`
   (`D`=daily, `S`=shift, `W`=weekly, `H`=hourly; tags `LOG100`–`LOG8000`,
   `UNIT`, `UDD`, `TLS`). Real BIFF, HTML-table and XML `.xls` exports are
   all sniffed and parsed.
2. **Energy parquet**: `PARQUET/energy_data_YYYY-YYYY.parquet` — long format,
   integrated directly.
3. **Equipment Excel**: `other source/<EQUIP>_data.xlsx` (e.g. `C-6001_data.xlsx`,
   `UTILITY U-600_data.xlsx`) — wide tables, Gregorian **or Jalali** dates.
4. **LAB Excel**: `LAB-1401-1405/U600-<jy>-<q>.xlsx` — Jalali (Persian) dates
   converted automatically.
5. **FORMULA Excel**: `FORMUL CALC/U-600-FORMOLA-1401.xlsx … 1405`.
6. **Knowledge**: `process document/kb.json`, `deepseek_json_*.json`,
   `*.md`, `*.docx`, `*.pdf` (P&ID, training manual) → knowledge core.
7. **Prior project parquet**: long schema
   `(timestamp, tag, value, quality, section)` — integrated as-is.

## Configuration / پیکربندی

- `u600/config/balance_config.json` — mass/energy balance definitions
- `u600/config/design_conditions.json` — design values for KPIs
- CLI: `--db` DuckDB file, `--root` working root

## Tests / تست‌ها

```bash
python -m pytest tests -q
```

21 tests cover: Jalali↔Gregorian conversion, DCS/parquet/Excel/lab readers,
incremental refresh, equipment registry, log-sheets, anomalies, balances,
80/20 training with R²/p-value/VIF, clustering, real-time prediction,
knowledge retrieval & refusal, agent routing, KPI and reports.

## Architecture / معماری

```
data folder ──▶ scanner ──▶ readers ──▶ standard long schema ──▶ DuckDB
                                                   │
        ┌──────────────┬───────────────┬───────────┼────────────┬──────────┐
   log-sheets     anomalies      balances    modeling      KPI      knowledge core
   (feature 6,7)  (feature 7)    (feature 5) (8,9,10,12,   (15,16)   (2,13,19)
                                             17,21)
                                                   │
                                              agents (13,14,18) ──▶ FastAPI + dashboard ──▶ reports (22)
```

License: MIT
