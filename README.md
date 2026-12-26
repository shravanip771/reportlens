# ReportLens

ReportLens is a Streamlit analytics and RAG web app for analyzing Infosys and TCS annual reports (FY2023–FY2026).
It pairs verified consolidated financial dashboards with a cited Q&A assistant that retrieves passages from 12,869 indexed PDF chunks and answers strictly from retrieved context.

---

## Features

- **Executive Overview Dashboard:** Interactive FY2023–FY2026 KPI view (defaults to FY2026) with clickable Revenue Flow bars, a combined TCS vs. Infosys revenue share donut chart, a formatted auditable financial ledger, and CSV export (`financial_summary_fy23_fy26.csv`).
- **Company Comparison:** Four distinct charts comparing TCS and Infosys across FY2023–FY2026 — grouped bar (revenue), straight-line trend (net profit margin %), filled area (revenue per employee), and horizontal dumbbell (net profit gap).
- **Cited Report Q&A (RAG):**
  - **Hybrid Retrieval:** Combines persistent ChromaDB vector search (`ONNXMiniLM_L6_V2`) with an in-memory pure-Python BM25 keyword index via Reciprocal Rank Fusion (`RRF_K = 60`, default `k = 10`).
  - **Smart Report Scoping:** Detects named companies (`TCS` / `Tata Consultancy Services`, `Infosys`), years, fiscal spans (`2024-25`), explicit company–year pairs, ranges (`FY23 to FY26`), and `"latest"` / `"most recent"` when querying `"All reports"`.
  - **Statement-Intent Boost & Context Expansion:** Prioritizes genuine primary financial statement headings (excluding auditor reports, TOC dot-leaders, and function-wise notes) and adds neighboring same-page chunks (`window=1`, `max_extra=8`) to keep statement tables together.
  - **BM25-Only PDF Cleanup:** Repairs known PDF spacing and glyph artifacts (such as `ϰ` → `4` in `tcs-2025` and split words in `tcs-2026`) solely inside the BM25 index without modifying original chunk text or citations.
  - **Strict Grounding & Citation Checks:** Distinguishes reported consolidated `"Profit for the year"`, shareholders' attributable profit, non-controlling interests, and adjusted figures excluding exceptional items. Flags any unverified single or grouped `[report, page N]` citations against retrieved chunks.
  - **Resilient Gemini Integration:** Uses `gemini-3.8-flash` by default (overridable via the `GEMINI_MODEL` environment variable only, not `.streamlit/secrets.toml`). Retries each model twice (`1.5s` then `3.0s` wait) on temporary `503`/`UNAVAILABLE`/`429`/`RESOURCE_EXHAUSTED` errors before falling back through `gemini-3.5-flash-lite` and `gemini-3.1-flash-lite` (deduplicated via `dict.fromkeys`), with user-friendly error banners in the UI.
- **Persistent Incremental Indexing:** Stores embeddings in `data/chroma_db/` using content-hash chunk IDs and batches of `32` with live batch/elapsed/ETA progress output, allowing interrupted indexing to resume safely.

---

## Tech Stack

- **Language:** Python 3.13
- **UI & Charts:** Streamlit, Plotly, Pandas
- **PDF Ingestion:** `pypdf` (`900`-character chunks, `150`-character overlap, 1-based PDF page numbers)
- **Vector Store & Embeddings:** `chromadb==1.5.9`, `tokenizers==0.23.3`, default local `ONNXMiniLM_L6_V2`
- **Keyword Search & Fusion:** Pure-Python BM25 + Reciprocal Rank Fusion (standard library only)
- **LLM:** `google-genai` (`gemini-3.8-flash`, fallback: `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite`)

---

## Architecture

```mermaid
flowchart TD
    A["Annual Report PDFs<br/>(Infosys & TCS, FY2023–FY2026)"] -->|"ingest.py (pypdf)"| B["data/chunks.json<br/>(12,869 chunks: text, report, page)"]
    B --> C["ChromaDB PersistentClient<br/>(data/chroma_db, ONNXMiniLM_L6_V2)"]
    B --> D["In-Memory BM25 Index<br/>(PDF spacing/glyph cleanup + stopwords)"]
    Q["User Question<br/>(app.py — Ask the Reports)"] --> S["detect_target_reports()<br/>(company, year, pairs, ranges, latest)"]
    S --> C
    S --> D
    C --> R["Reciprocal Rank Fusion<br/>+ primary statement intent boost"]
    D --> R
    R --> E["expand_adjacent_chunks()<br/>(same report & page, window=1, max_extra=8)"]
    E --> P["build_prompt() + Gemini API<br/>(with 503/429 model fallback)"]
    P --> V["unverified_citations()<br/>(single & grouped citation check)"]
    V --> U["Streamlit UI<br/>(rendered Markdown + source passages)"]
    F["data/financials.csv<br/>(8 verified rows)"] --> W["Overview & Comparison Dashboards<br/>(Plotly + CSV export)"]
```

---

## Evaluation Results

Tested with `evaluate.py` using base `search(..., k = 10)` hybrid retrieval (Vector + BM25 + RRF + statement-intent boost) with the `report` filter passed directly from each CSV row (without `detect_target_reports()` or `expand_adjacent_chunks()`):

| Evaluation Set | Questions | Metric | Score |
|---|---:|---|---:|
| Development set (`eval/questions.csv`) | 18 *(+2 out-of-scope skipped by `dropna()`)* | Expected page in top 10 | **15 / 18 (83%)** |
| Unseen hold-out set (`eval/questions_unseen.csv`) | 6 | Main page only in top 10 | **5 / 6 (83%)** |
| Unseen hold-out set (`eval/questions_unseen.csv`) | 6 | Any accepted page (`eval/unseen_alternates.txt`) | **6 / 6 (100%)** |

> **Important:** These scores measure **PDF page retrieval** (whether the expected PDF page appears in the top 10 retrieved chunks), **not** the correctness or completeness of generated Gemini answers.

---

## Screenshots

### Executive Overview Dashboard
![Executive Overview Dashboard](docs/overview.PNG)

### TCS vs. Infosys Comparison
![TCS vs. Infosys Comparison](docs/comparison.PNG)

### Ask the Reports — Query Interface
![Ask the Reports Query Interface](docs/ask_report.PNG)

### Cited Analyst Brief — Executive Summary (`TCS vs Infosys AI, FY2025?`)
![Cited Analyst Brief — Executive Summary](docs/ask_report%201.PNG)

### Cited Analyst Brief — Key Details & Numbers
![Cited Analyst Brief — Key Details and Numbers](docs/ask_report%202.PNG)

### Cited Analyst Brief — Nuances / Risks / Outlook & Supporting Passages
![Cited Analyst Brief — Nuances, Risks, Outlook and Supporting Passages](docs/ask_report%203.PNG)

---

## How to Run on Windows (PowerShell)

1. **Clone the repository and enter the folder:**
   ```powershell
   git clone https://github.com/shravanip771/reportlens.git
   cd reportlens
   ```

2. **Create and activate a virtual environment, then install dependencies:**
   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
   *(If PowerShell blocks `Activate.ps1` due to execution policy, skip activation and run `.\venv\Scripts\pip.exe install -r requirements.txt`, then invoke `.\venv\Scripts\python.exe` directly as shown below.)*

3. **Set your Gemini API key** (never commit keys to Git):
   - Option A — create `.streamlit\secrets.toml`:
     ```toml
     GEMINI_API_KEY = "your-api-key-here"
     ```
   - Option B — set an environment variable for the current terminal session:
     ```powershell
     $env:GEMINI_API_KEY = "your-api-key-here"
     ```
   *(Optional: override the primary model via environment variable only — `$env:GEMINI_MODEL = "model-name"`. `rag.py` does not read `GEMINI_MODEL` from `.streamlit/secrets.toml`.)*

4. **Download the annual report PDFs locally (required for Q&A):**
   - `data/chunks.json` and the source PDFs are **not** included in this repository (only `data/financials.csv` is included for the dashboards). Both `app.py` (Ask the Reports) and `evaluate.py` require `data/chunks.json` to exist locally.
   - Download the FY2022-23 through FY2025-26 integrated annual report PDFs from the official investor relations portals:
     - **Infosys:** https://www.infosys.com/investors/reports-filings/quarterly-results-annual-reports.html (latest report: https://www.infosys.com/investors/reports-filings/annual-report/annual-reports/ar-2025-26.html)
     - **TCS:** https://www.tcs.com/investor-relations/financial-statements (hub: https://www.tcs.com/investor-relations)
   - Save them using these exact `<company>-<year>.pdf` filenames (required by `detect_target_reports()`, citations, and `eval/*.csv`):
     ```text
     data\Infosys\infosys-2023.pdf   (FY 2022-23)
     data\Infosys\infosys-2024.pdf   (FY 2023-24)
     data\Infosys\infosys-2025.pdf   (FY 2024-25)
     data\Infosys\infosys-2026.pdf   (FY 2025-26)
     data\TCS\tcs-2023.pdf           (FY 2022-23)
     data\TCS\tcs-2024.pdf           (FY 2023-24)
     data\TCS\tcs-2025.pdf           (FY 2024-25)
     data\TCS\tcs-2026.pdf           (FY 2025-26)
     ```

5. **Extract text chunks into `data\chunks.json`:**
   ```powershell
   .\venv\Scripts\python.exe ingest.py
   ```

6. **Run the Streamlit app:**
   ```powershell
   .\venv\Scripts\streamlit.exe run app.py
   ```
   - On the first run of **Ask the Reports** (or `evaluate.py`), ChromaDB builds `data\chroma_db\` locally using `ONNXMiniLM_L6_V2`. Progress (batch number, elapsed time, and ETA) prints in the terminal. Subsequent runs reuse the persisted index (note: if you change chunk-ID formatting later, delete `data\chroma_db\` locally and rebuild to avoid duplicate rows).

7. **Run the retrieval evaluation (optional):**
   ```powershell
   .\venv\Scripts\python.exe evaluate.py
   ```

---

## Limitations

- **Retrieval-only automated evaluation:** `evaluate.py` checks whether the expected PDF page is retrieved in the top 10 chunks; it does not automatically grade generated Gemini prose or verify every number in an answer.
- **Small evaluation sets:** Results are measured on 18 development questions and 6 unseen questions, so they are directional rather than statistically comprehensive.
- **Slow first-time local embedding:** Generating embeddings for all 12,869 chunks on CPU-only hardware takes substantial time (e.g., ~28 minutes on an Intel i3-4005U with 8 GB RAM) before being persisted in `data/chroma_db/`.
- **PDF extraction artifacts:** Source PDFs contain font-mapping and spacing quirks (such as `ϰ` for digit `4` in `tcs-2025` and split characters/digits in `tcs-2026`). Normalization is applied inside the in-memory BM25 index only; raw extracted chunk text shown to users and Gemini still reflects `pypdf`'s output.
- **Split multi-chunk tables:** `expand_adjacent_chunks(window=1)` covers neighboring chunks on the same page, so statements spanning 3–4 chunks (like shareholder/non-controlling interest splits on the lower half of a P&L page) may still omit the lowest rows depending on which chunk matched first.
- **Manual dashboard CSV:** `data/financials.csv` is manually verified and maintained rather than extracted automatically from PDF tables.
- **External API availability:** Answer generation depends on the Gemini API; temporary `503` high-demand or `429` rate-limit errors trigger retries and fallback models, and if all fail, the UI displays an error banner without inventing an answer.
- **Local derived data & ChromaDB storage:** Both `data/chunks.json` and `data/chroma_db/` (plus source PDFs) are excluded from Git, so each fresh environment downloads the PDFs and generates `data/chunks.json` and `data/chroma_db/` locally.
