# Tonoplast Run & Operations Guide (`docs/run-guide.md`)

Guide to running **Tonoplast Community** locally via Docker or Python, uploading your own CSV/Excel/PDF datasets, querying the REST API, and running the automated test suite.

---

## 1. Local Docker Deployment (UI + REST API)

Launch the containerized stack (persistent DuckDB database + unified FastAPI REST API and React Cockpit UI):

```bash
docker compose up -d
```

- **Cockpit UI**: `http://localhost:8000`
- **API & Swagger OpenAPI Docs**: `http://localhost:8000/docs`
- **Health Endpoint**: `http://localhost:8000/health`

Shut down with:

```bash
docker compose down
```

---

## 2. Local Python Development Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
Copy-Item .env.example .env
```

For PDF table ingestion, install the optional extra in the Python runtime: `pip install -e ".[dev,pdf]"`. For a packaged installation, use `pip install "tonoplast[pdf]"`.

### Launch Services Locally

Run the unified **FastAPI REST Server + React Cockpit UI (`:8000`)** via the `tonoplast` CLI:

```powershell
# Start unified API + Cockpit UI on a clean workspace (set TONOPLAST_DEMO_MODE=true or pass --demo for sample data)
tonoplast serve --demo

# Launch native desktop window with persistent local plant workspaces
tonoplast desktop

# Validate CSV/XLSX files against TABLE_SCHEMAS before loading
tonoplast validate path/to/asn_lines_raw.csv --table ASN_LINES_RAW

# Run headless DuckDB reconciliation and export the 6-sheet workbook
tonoplast audit --demo --out tonoplast_reconciliation_pack.xlsx
```

Or launch directly with Uvicorn:

```powershell
.\.venv\Scripts\python.exe -m uvicorn tonoplast.api.server:app --host 0.0.0.0 --port 8000 --reload
```

---

## 3. Clean Plant Startup & Importing Real Data

By default (`TONOPLAST_DEMO_MODE=false`), Tonoplast initializes empty DuckDB schema tables (`0` rows) and lets you load your own CSV/Excel/PDF files or click **Load Demo Plant Dataset** in **Dispatch Exception Queue** (or **Workspace → Load Demo Plant Dataset**) for evaluation.

Text-based PDFs with extractable tables are supported through pdfplumber. The loader uses table headers, preserves cell values as strings, removes repeated header rows, and records source-page numbers. Scanned/image-only files need OCR first. Supported Excel formats are `.xlsx` and `.xlsm`; re-save legacy `.xls` files as `.xlsx` or `.csv` before upload.

Download blank CSV or multi-sheet Excel templates from **Import & Column Mapper** (or the REST API):

```bash
# Download a 10-sheet starter Excel workbook (guide + 9 canonical sheets)
curl -o tonoplast_starter_templates.xlsx "http://localhost:8000/api/v1/templates?include_examples=true"

# Upload a supplier CSV/XLSX sheet
curl -X POST http://localhost:8000/api/v1/ingest/ASN_LINES_RAW \
  -F "file=@path/to/supplier_dispatches.xlsx"

# Download the 6-sheet Excel Reconciliation & 3-Way AP Discrepancy Pack
curl -o tonoplast_reconciliation_pack.xlsx http://localhost:8000/api/v1/export/reconciliation
```

### Multi-Currency & Locale Configuration
Configure `TONOPLAST_CURRENCY_CODE` (`INR`, `USD`, `EUR`, `GBP`), optional `TONOPLAST_CURRENCY_SYMBOL`, `TONOPLAST_TIMEZONE`, and `TONOPLAST_NUMBER_FORMAT` (`auto`, `indian`, or `compact`) in `.env` or container environment variables.

### Optional API Authentication & Upload Limits
- Set `TONOPLAST_API_KEY` to require `Authorization: Bearer <key>` or `X-API-Key: <key>` on all `/api/v1/*` routes (`/health` remains open for container probes).
- Set `TONOPLAST_MAX_UPLOAD_MB` (default `25`) to cap CSV/Excel/PDF upload size and `TONOPLAST_CORS_ORIGINS` (comma-separated origins) to allow cross-origin browser API calls.
- Set `TONOPLAST_RATE_LIMIT_PER_MIN` (default `0`, off) for a per-client-IP sliding 60-second limit on `/api/v1/*`. Requests over the limit receive HTTP `429` and `Retry-After`, even when API-key authentication would fail. Use proxy-level limits for reverse proxies or multiple workers.

### Optional PII Hashing & Offline Anonymization
Set `TONOPLAST_PII_COLUMNS` to comma-separated canonical column names, such as `vehicle_lorry_no,carrier_name`, and `TONOPLAST_PII_SALT` to a secret salt. Ingestion replaces the configured column values with deterministic `PII-<16 hex>` HMAC-SHA256 tokens before writing CSV or DuckDB; blank and already-hashed values remain unchanged. Use the same secret salt for related data where consistent joins are needed.

Before sharing sample CSV/XLSX exports, use the local [anonymizer script](https://github.com/tonoplast-labs/tonoplast/blob/main/scripts/anonymize_export.py) from the repository root:

On v0.3.7, running the script directly can trigger a circular import between the ingestion and engine packages. Until that is resolved, initialize the engine before running the script:

```powershell
python -c "import tonoplast.engine; import runpy; runpy.run_path('scripts/anonymize_export.py', run_name='__main__')" path/to/purchase_orders.csv path/to/dispatches.xlsx --out-dir anonymized_export
```

The script tokenizes selected identifier/name columns, scales selected price/amount columns, and writes separate `*_anonymized.csv` files. It uses one salt and scale per invocation; review the output for any remaining sensitive values before sharing.

### Optional Webhook & Shortage Alerts
- `TONOPLAST_WEBHOOK_URL` sends JSON events (including tenant/plant IDs); `TONOPLAST_SLACK_WEBHOOK_URL` sends a Slack/Teams `{"text": ...}` message. Leave unset to keep those built-in sinks disabled. Configuring them sends operational details to the chosen destinations.
- Override approvals and critical BOM shortage alerts go to registered sinks. Call the following endpoint periodically to dispatch newly critical lines (positive deficit and hours to starvation below the requested horizon). The default horizon is `TONOPLAST_PLANNING_HORIZON_HOURS`.

```bash
curl -X POST "http://localhost:8000/api/v1/alerts/shortages?horizon_hours=48"
```

Include the configured API-key header if required. Repeat calls suppress already-alerted schedule/component pairs until they recover within the active client; the deduplication is in memory. A failed sink is logged rather than blocking the request, so the response's `alerts_sent` is not proof of successful delivery.

Supported tables (`TABLE_SCHEMAS` in [`src/tonoplast/ingestion/loader.py`](https://github.com/tonoplast-labs/tonoplast/blob/main/src/tonoplast/ingestion/loader.py)):
- `ASN_LINES_RAW`
- `PURCHASE_ORDER_LINES`
- `WAREHOUSE_INVENTORY_LEDGER`
- `BILL_OF_MATERIALS`
- `ITEM_MASTER`
- `PRODUCTION_SCHEDULES`
- `SUPPLIER_MASTER`
- `SUPPLIER_CATALOG_CROSS_REF`
- `SUPPLIER_INVOICES`

To regenerate the built-in synthetic sample dataset (`seed = 202610`):

```powershell
.\.venv\Scripts\python.exe -m tonoplast.data_generator.generate_all --extra-asns 480
```

---

## 4. Running Automated Tests & Benchmarks

```powershell
# Run full unit, ingestion, API, and cockpit test suites
.\.venv\Scripts\python.exe -m pytest -v

# Run DuckDB vs row-by-row Python ETL scale benchmark (500 to 10,000 rows + 1M aggregation)
.\.venv\Scripts\python.exe -m tonoplast.benchmarks.scale_benchmark --million-rows
```
