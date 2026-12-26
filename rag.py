import hashlib
import json
import math
import os
import re
import time
from collections import Counter, defaultdict
from pathlib import Path

import chromadb
from google import genai
from google.genai.errors import ClientError, ServerError

DEFAULT_CHUNKS_PATH = Path("data/chunks.json")
DEFAULT_DB_PATH = Path("data/chroma_db")
COLLECTION_NAME = "reports"
BATCH_SIZE = 32
DEFAULT_TOP_K = 10
RRF_K = 60

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
FALLBACK_MODELS = list(dict.fromkeys([MODEL, "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]))

_BM25_CACHE = {}
_PAGE_CHUNKS_CACHE = {}
_TOKEN_RE = re.compile(r"[a-z0-9]+")

_STOP_WORDS = {
    "the", "a", "an", "of", "in", "on", "to", "for", "and", "or", "is", "was",
    "were", "are", "be", "been", "what", "how", "did", "does", "do", "by", "with",
    "from", "at", "as", "its", "their", "this", "that", "has", "have", "per",
    "many", "which", "who", "when", "where", "there", "being", "about", "using",
}

_BM25_WORD_FIXES = [
    (re.compile(r"\bc\s*onsol\s*i\s*d\s*ated\b", re.I), "consolidated"),
    (re.compile(r"\bf\s*i\s*nanci\s*al\b", re.I), "financial"),
    (re.compile(r"\bs\s*tatem\s*ent(s?)\b", re.I), r"statement\1"),
    (re.compile(r"\bpro\s*f\s*it(s?)\b", re.I), r"profit\1"),
    (re.compile(r"\bop\s*erati\s*ng\b", re.I), "operating"),
    (re.compile(r"\brev\s*enue(s?)\b", re.I), r"revenue\1"),
    (re.compile(r"\bin\s*come\b", re.I), "income"),
    (re.compile(r"\bex\s*pen\s*se(s?)\b", re.I), r"expense\1"),
    (re.compile(r"\bth\s*e\b", re.I), "the"),
    (re.compile(r"\by\s*ear(s?)\b", re.I), r"year\1"),
    (re.compile(r"\bn\s*ote(s?)\b", re.I), r"note\1"),
    (re.compile(r"\bdiv\s*idend(s?)\b", re.I), r"dividend\1"),
    (re.compile(r"\bmar\s*gin(s?)\b", re.I), r"margin\1"),
    (re.compile(r"\beq\s*uity\b", re.I), "equity"),
    (re.compile(r"\bex\s*ceptional\b", re.I), "exceptional"),
    (re.compile(r"\bper\s*manent\b", re.I), "permanent"),
    (re.compile(r"\bhead\s*count\b", re.I), "headcount"),
    (re.compile(r"\bemp\s*loyee(s?)\b", re.I), r"employee\1"),
    (re.compile(r"\bcom\s*pany\b", re.I), "company"),
    (re.compile(r"\boperat\s*ions\b", re.I), "operations"),
    (re.compile(r"\bmar\s*ch\b", re.I), "march"),
    (re.compile(r"\btot\s*al\b", re.I), "total"),
    (re.compile(r"\bfor\s+th\s+e\b", re.I), "for the"),
]

_FINANCIAL_STATEMENT_TRIGGERS = (
    "consolidated statement of profit and loss",
    "standalone statement of profit and loss",
    "statement of profit and loss",
    "profit for the year",
    "profit for the period",
    "profit attributable to",
    "total comprehensive income",
    "consolidated balance sheet",
    "consolidated statement of cash flows",
)

# Modest RRF boost (~1.5x rank-1 RRF contribution) applied ONLY when query asks for a primary statement.
_STATEMENT_INTENT_BOOST = 0.025
_STATEMENT_INTENT_PATTERNS = {
    "pnl": re.compile(
        r"\b(consolidated\s+statement\s+of\s+profit\s+and\s+loss|"
        r"statement\s+of\s+profit\s+and\s+loss|"
        r"profit\s+for\s+the\s+year|profit\s+for\s+the\s+period|"
        r"net\s+profit|income\s+statement|profit\s+and\s+loss|p\s*&\s*l)\b",
        re.I,
    ),
    "balance_sheet": re.compile(
        r"\b(consolidated\s+balance\s+sheet|balance\s+sheet|"
        r"total\s+assets|equity\s+and\s+liabilities)\b",
        re.I,
    ),
}
_TOC_DOT_LEADER_RE = re.compile(r"[.…]{5,}")
_BOILERPLATE_MARKERS = (
    "independent auditor",
    "report on the audit",
    "basis for opinion",
    "key audit matters",
    "table of contents",
    "function-wise classification",
)


def _detect_statement_intents(query):
    """Return requested primary financial statement intents (empty set for broad/non-statement queries)."""
    if not query:
        return set()
    return {
        intent
        for intent, pat in _STATEMENT_INTENT_PATTERNS.items()
        if pat.search(query)
    }


def _is_primary_statement_chunk(chunk, intents, prefer_standalone=False):
    """True only for genuine primary statement table chunks, excluding TOC, auditor reports & prose."""
    if not intents:
        return False
    raw = chunk.get("text", "")
    if _TOC_DOT_LEADER_RE.search(raw):
        return False
    norm = _normalize_for_bm25(raw)
    if any(marker in norm for marker in _BOILERPLATE_MARKERS):
        return False

    if "pnl" in intents:
        heading = "standalone statement of profit and loss" if prefer_standalone else "consolidated statement of profit and loss"
        if heading in norm and any(cue in norm for cue in ("revenue from operations", "year ended", "crore")):
            return True

    if "balance_sheet" in intents:
        heading = "standalone balance sheet" if prefer_standalone else "consolidated balance sheet"
        if heading in norm and any(cue in norm for cue in ("as at march", "total assets", "equity and liabilities", "crore")):
            return True

    return False

_COMPANY_PATTERNS = {
    "tcs": re.compile(r"\b(tcs|tata\s+consultancy\s+services)\b", re.I),
    "infosys": re.compile(r"\binfosys\b", re.I),
}
_FY_SPAN_RE = re.compile(r"\b(20\d{2})\s*[-–]\s*(\d{2,4})\b")
_FY_RANGE_RE = re.compile(
    r"\b(?:fy\s*'?\s*)?(20\d{2}|\d{2})\s+(?:to|through)\s+(?:fy\s*'?\s*)?(20\d{2}|\d{2})\b",
    re.I,
)
_COMPANY_YEAR_PAIR_RE = re.compile(
    r"\b(tcs|tata\s+consultancy\s+services|infosys)(?:'s)?\s+(?:in\s+|for\s+)?"
    r"(?:fy\s*'?\s*(20\d{2}|\d{2})|(202\d))\b",
    re.I,
)
_UNMATCHED_YEAR_RE = re.compile(r"\bfy\s*'?\s*(?:20\d{2}|\d{2})\b|\b202\d\b", re.I)
_LATEST_RE = re.compile(r"\b(latest|most\s+recent)\b", re.I)


def _normalize_company(raw_name):
    return "tcs" if raw_name.lower().startswith(("tcs", "tata")) else "infosys"


def _normalize_for_bm25(text):
    """Repair PDF spacing/glyph artifacts ONLY for in-memory BM25 matching."""
    cleaned = text.replace("\u03f0", "4")
    # Collapse spaces around commas inside numbers ("48, 797" -> "48,797") without merging separate columns.
    cleaned = re.sub(r"(\d)\s*,\s*(\d)", r"\1,\2", cleaned)
    # Collapse single split digit within a comma-formatted group ("48,7 97" -> "48,797").
    cleaned = re.sub(r"(,\d) (\d{2}\b)", r"\1\2", cleaned)
    for pat, repl in _BM25_WORD_FIXES:
        cleaned = pat.sub(repl, cleaned)
    return cleaned.lower()


def _tokenize(text):
    return [t for t in _TOKEN_RE.findall(_normalize_for_bm25(text)) if t not in _STOP_WORDS and len(t) > 1]


def _normalize_year(y_str):
    y = int(y_str)
    return y if y >= 2000 else 2000 + y


def detect_target_reports(query, available_reports):
    """Narrow 'All reports' to clearly named company/year reports; otherwise keep all reports."""
    if not query or not available_reports:
        return list(available_reports)

    companies = [name for name, pat in _COMPANY_PATTERNS.items() if pat.search(query)]
    years = set()

    # Normalize fiscal-year spans like "2024-25" or "2025-26" into their ending year (2025 / 2026).
    def _span_to_fy(m):
        start_y = int(m.group(1))
        end_y = _normalize_year(m.group(2))
        if end_y == start_y + 1:
            return f"FY{end_y}"
        return m.group(0)

    pair_text = _FY_SPAN_RE.sub(_span_to_fy, query)

    # Conservative fast path: pair each company with its explicit year ONLY when unambiguous.
    if len(companies) >= 2 and not _FY_RANGE_RE.search(pair_text):
        pairs = []
        for m in _COMPANY_YEAR_PAIR_RE.finditer(pair_text):
            comp = _normalize_company(m.group(1))
            yr = _normalize_year(m.group(2) or m.group(3))
            pairs.append((comp, yr))
        leftover = _COMPANY_YEAR_PAIR_RE.sub(" ", pair_text)
        paired_companies = {comp for comp, _ in pairs}
        if paired_companies == set(companies) and not _UNMATCHED_YEAR_RE.search(leftover):
            paired_reports = sorted({f"{comp}-{yr}" for comp, yr in pairs} & set(available_reports))
            if paired_reports:
                return paired_reports

    # Existing fallback logic for single-company, shared-year, range, or ambiguous queries.
    def _consume_fy_span(m):
        start_y = int(m.group(1))
        end_y = _normalize_year(m.group(2))
        if end_y == start_y + 1:
            years.add(end_y)
            return " "
        return m.group(0)

    remaining = _FY_SPAN_RE.sub(_consume_fy_span, query)

    # Ranges like "FY23 to FY26" or "from 2023 through 2026".
    for m in _FY_RANGE_RE.finditer(remaining):
        start_y = _normalize_year(m.group(1))
        end_y = _normalize_year(m.group(2))
        if 2000 <= start_y <= end_y <= 2099 and (end_y - start_y) <= 10:
            years.update(range(start_y, end_y + 1))

    # Explicit FY references like "FY25", "FY 2026", "FY'24".
    for m in re.finditer(r"\bfy\s*'?\s*(20\d{2}|\d{2})\b", remaining, re.I):
        years.add(_normalize_year(m.group(1)))

    # Standalone 4-digit years like "2025", "2026".
    for m in re.finditer(r"\b(202\d)\b", remaining):
        years.add(int(m.group(1)))

    if not companies and not years:
        if _LATEST_RE.search(query):
            latest_per_company = {}
            for r in available_reports:
                m = re.match(r"^([a-z0-9]+)-(\d{4})$", r.lower())
                if m:
                    comp, yr = m.group(1), int(m.group(2))
                    if comp not in latest_per_company or yr > latest_per_company[comp][0]:
                        latest_per_company[comp] = (yr, r)
            if latest_per_company:
                return sorted(v[1] for v in latest_per_company.values())
        return list(available_reports)

    filtered = list(available_reports)
    if companies:
        filtered = [r for r in filtered if any(r.lower().startswith(f"{c}-") for c in companies)]
    if years:
        year_strs = {str(y) for y in years}
        by_year = [r for r in filtered if any(r.endswith(f"-{ys}") for ys in year_strs)]
        if by_year:
            filtered = by_year
        elif not companies:
            return list(available_reports)
    elif _LATEST_RE.search(query):
        latest_per_company = {}
        for r in filtered:
            m = re.match(r"^([a-z0-9]+)-(\d{4})$", r.lower())
            if m:
                comp, yr = m.group(1), int(m.group(2))
                if comp not in latest_per_company or yr > latest_per_company[comp][0]:
                    latest_per_company[comp] = (yr, r)
        if latest_per_company:
            return sorted(v[1] for v in latest_per_company.values())

    return filtered if filtered else list(available_reports)


def _get_page_chunks_map(chunks_path=DEFAULT_CHUNKS_PATH):
    """Cache original chunks grouped by (report, page) in PDF extraction order."""
    key = str(Path(chunks_path).resolve())
    if key in _PAGE_CHUNKS_CACHE:
        return _PAGE_CHUNKS_CACHE[key]

    chunks = json.loads(Path(chunks_path).read_text(encoding="utf-8"))
    by_rp = defaultdict(list)
    for c in chunks:
        by_rp[(c["report"], int(c["page"]))].append(
            {"report": c["report"], "page": int(c["page"]), "text": c["text"]}
        )
    _PAGE_CHUNKS_CACHE[key] = by_rp
    return by_rp


def _is_financial_statement_chunk(chunk):
    norm = _normalize_for_bm25(chunk["text"])
    return any(trigger in norm for trigger in _FINANCIAL_STATEMENT_TRIGGERS)


def expand_adjacent_chunks(chunks, chunks_path=DEFAULT_CHUNKS_PATH, window=1, max_extra=8):
    """Add neighboring chunks from the SAME (report, page) for financial statement hits."""
    if not chunks or window <= 0 or max_extra <= 0:
        return list(chunks)

    by_rp = _get_page_chunks_map(chunks_path)
    seen = {_chunk_key(c) for c in chunks}
    expanded = []
    extra_added = 0

    for c in chunks:
        expanded.append(c)
        if extra_added >= max_extra or not _is_financial_statement_chunk(c):
            continue
        page_list = by_rp.get((c["report"], int(c["page"])), [])
        pos = next((i for i, item in enumerate(page_list) if item["text"] == c["text"]), None)
        if pos is None:
            continue
        for offset in range(-window, window + 1):
            if offset == 0 or extra_added >= max_extra:
                continue
            ni = pos + offset
            if 0 <= ni < len(page_list):
                neighbor = page_list[ni]
                nk = _chunk_key(neighbor)
                if nk not in seen:
                    seen.add(nk)
                    expanded.append(neighbor)
                    extra_added += 1

    return expanded


def _build_chunk_ids(chunks):
    seen = defaultdict(int)
    ids = []
    for c in chunks:
        base = f"{c['report']}|{c['page']}|{c['text']}"
        h = hashlib.sha1(base.encode("utf-8")).hexdigest()[:16]
        seen[h] += 1
        ids.append(f"{h}-{seen[h]}")
    return ids


def _get_existing_ids(collection, page_size=5000):
    total = collection.count()
    existing = set()
    for offset in range(0, total, page_size):
        res = collection.get(include=[], limit=page_size, offset=offset)
        existing.update(res.get("ids", []))
    return existing


def build_index(
    chunks_path=DEFAULT_CHUNKS_PATH,
    db_path=DEFAULT_DB_PATH,
    batch_size=BATCH_SIZE,
    max_chunks=None,
    show_progress=True,
):
    chunks_path = Path(chunks_path)
    db_path = Path(db_path)
    db_path.mkdir(parents=True, exist_ok=True)

    chunks = json.loads(chunks_path.read_text(encoding="utf-8"))
    if max_chunks is not None:
        chunks = chunks[:max_chunks]

    ids = _build_chunk_ids(chunks)
    client = chromadb.PersistentClient(path=str(db_path))
    collection = client.get_or_create_collection(COLLECTION_NAME)

    existing_ids = _get_existing_ids(collection)
    to_add = [(cid, c) for cid, c in zip(ids, chunks) if cid not in existing_ids]

    if show_progress:
        print(
            f"ChromaDB ({db_path}): {len(existing_ids)} stored, "
            f"{len(chunks) - len(to_add)} already indexed, {len(to_add)} new to embed.",
            flush=True,
        )

    if to_add:
        total_batches = math.ceil(len(to_add) / batch_size)
        start = time.time()
        done = 0
        for b_idx in range(total_batches):
            batch = to_add[b_idx * batch_size : (b_idx + 1) * batch_size]
            collection.add(
                ids=[cid for cid, _ in batch],
                documents=[c["text"] for _, c in batch],
                metadatas=[{"report": c["report"], "page": c["page"]} for _, c in batch],
            )
            done += len(batch)
            if show_progress:
                elapsed = time.time() - start
                rate = elapsed / done
                eta = rate * (len(to_add) - done)
                e_m, e_s = divmod(int(elapsed), 60)
                t_m, t_s = divmod(int(eta), 60)
                e_str = f"{e_m}m {e_s:02d}s" if e_m else f"{elapsed:.1f}s"
                t_str = f"{t_m}m {t_s:02d}s" if t_m else f"{eta:.1f}s"
                print(
                    f"Batch {b_idx + 1}/{total_batches} ({done}/{len(to_add)} chunks) "
                    f"| elapsed: {e_str} | ETA: {t_str}",
                    flush=True,
                )

    return collection


def _get_bm25_index(chunks_path=DEFAULT_CHUNKS_PATH):
    key = str(Path(chunks_path).resolve())
    if key in _BM25_CACHE:
        return _BM25_CACHE[key]

    chunks = json.loads(Path(chunks_path).read_text(encoding="utf-8"))
    by_report = defaultdict(list)
    for c in chunks:
        toks = _tokenize(c["text"])
        by_report[c["report"]].append((c, Counter(toks), len(toks)))

    index = {}
    for report, docs in by_report.items():
        n_docs = len(docs)
        avg_dl = sum(dl for _, _, dl in docs) / max(1, n_docs)
        df = Counter()
        for _, tf, _ in docs:
            for term in tf.keys():
                df[term] += 1
        idf = {t: math.log(1 + (n_docs - freq + 0.5) / (freq + 0.5)) for t, freq in df.items()}
        index[report] = (docs, avg_dl, idf)

    _BM25_CACHE[key] = index
    return index


def _bm25_search(query, report, limit=30, k1=1.5, b=0.75):
    bm25_idx = _get_bm25_index()
    q_terms = _tokenize(query)
    if not q_terms:
        return []

    target_reports = [report] if report else list(bm25_idx.keys())
    scored = []
    for r in target_reports:
        if r not in bm25_idx:
            continue
        docs, avg_dl, idf = bm25_idx[r]
        for chunk, tf, dl in docs:
            score = 0.0
            for t in q_terms:
                if t not in tf:
                    continue
                freq = tf[t]
                denom = freq + k1 * (1 - b + b * dl / max(1.0, avg_dl))
                score += idf[t] * (freq * (k1 + 1)) / denom
            if score > 0:
                scored.append((score, chunk))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [c for _, c in scored[:limit]]


def _chunk_key(c):
    return (c["report"], c["page"], c["text"])


def search(index, query, report=None, k=DEFAULT_TOP_K, use_hybrid=True):
    pool_k = max(30, k * 3) if use_hybrid else k
    where = {"report": report} if report else None
    # Over-fetch gently when deduplicating pre-existing duplicate DB entries (does not modify chroma_db).
    vec_res = index.query(query_texts=[query], n_results=pool_k * 2, where=where)

    vec_chunks = []
    vec_seen = set()
    docs = vec_res.get("documents", [[]])[0]
    metas = vec_res.get("metadatas", [[]])[0]
    for text, meta in zip(docs, metas):
        cand = {"report": meta["report"], "page": meta["page"], "text": text}
        ck = _chunk_key(cand)
        if ck not in vec_seen:
            vec_seen.add(ck)
            vec_chunks.append(cand)
            if len(vec_chunks) >= pool_k:
                break

    if not use_hybrid:
        return vec_chunks[:k]

    bm25_chunks = _bm25_search(query, report=report, limit=pool_k)
    intents = _detect_statement_intents(query)
    prefer_standalone = bool(re.search(r"\bstandalone\b", query, re.I)) and not bool(
        re.search(r"\bconsolidated\b", query, re.I)
    )

    scores = defaultdict(float)
    chunk_map = {}
    for rank, c in enumerate(vec_chunks, start=1):
        ck = _chunk_key(c)
        chunk_map[ck] = c
        scores[ck] += 1.0 / (RRF_K + rank)
    for rank, c in enumerate(bm25_chunks, start=1):
        ck = _chunk_key(c)
        chunk_map[ck] = c
        scores[ck] += 1.0 / (RRF_K + rank)

    if intents:
        for ck, c in chunk_map.items():
            if _is_primary_statement_chunk(c, intents, prefer_standalone=prefer_standalone):
                scores[ck] += _STATEMENT_INTENT_BOOST

    ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    return [chunk_map[ck] for ck, _ in ranked[:k]]


def search_each(index, query, reports, k=3):
    out = []
    for r in reports:
        out.extend(search(index, query, report=r, k=k, use_hybrid=True))
    return out


def build_prompt(question, chunks):
    context = "\n\n".join(
        f"[{c['report']}, page {c['page']}]\n{c['text']}" for c in chunks
    )
    return f"""You are a senior financial and business analyst preparing a clear, well-structured brief from company annual reports.

Use ONLY the provided context below. Do NOT invent numbers, dates, or page numbers.
If the context does not contain the answer, say: "I could not find this in the reports."

Financial metric accuracy rules:
- Strictly distinguish between:
  1. Reported consolidated "Profit for the year" (statutory bottom line, including exceptional items and non-controlling interests).
  2. Profit attributable to owners/shareholders of the Company (excludes non-controlling interests).
  3. Profit attributable to non-controlling interests.
  4. Adjusted / non-statutory profit figures (such as profit excluding exceptional items).
- For an unqualified question about reported net profit or "Profit for the year", prefer the reported consolidated "Profit for the year" from the audited Consolidated Statement of Profit and Loss when it is present in the context.
- Always preserve the source's exact financial metric label.
- Clearly disclose when any figure excludes exceptional items or comes from an MD&A / Board's Report summary rather than the audited Consolidated Statement of Profit and Loss.
- Never substitute an adjusted figure or profit excluding exceptional items for statutory reported "Profit for the year".
- Only mention missing profit figures or an absent Consolidated Statement of Profit and Loss when the question actually asks about profit or net profit; in that case, state the limitation clearly instead of silently substituting another metric or inventing an answer.

Format your response clearly for a business reader:
- **Executive Summary:** 2–3 sentences directly answering the question with the headline numbers or conclusion.
- **Key Details & Numbers:** Bullet points covering all relevant figures, YoY changes, segment/strategy details, or operational context found in the excerpts.
- **Nuances / Risks / Outlook:** Briefly note any important caveats relevant to the question (for example, standalone vs. consolidated, attributable profit vs. total profit for the year, non-controlling interests, or exceptional items). Do not comment on missing profit statements when the question is not about profit.

Cite every factual claim inline using the exact format [report name, page N] matching the context headers.

Context:
{context}

Question: {question}
"""


def answer(question, chunks, api_key):
    client = genai.Client(api_key=api_key)
    prompt = build_prompt(question, chunks)
    last_error = None

    for model_name in FALLBACK_MODELS:
        for attempt in range(2):
            try:
                response = client.models.generate_content(model=model_name, contents=prompt)
                return response.text
            except (ServerError, ClientError) as e:
                last_error = e
                msg = str(e).upper()
                if any(tok in msg for tok in ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED")):
                    time.sleep(1.5 * (attempt + 1))
                    continue
                raise

    raise RuntimeError(f"All Gemini models are temporarily busy: {last_error}")


def unverified_citations(reply, chunks):
    valid = {(c["report"], int(c["page"])) for c in chunks}
    bad = []
    # Match both single ([report, page N]) and grouped ([r1, page N, r2, page M]) citations.
    for bracket in re.findall(r"\[([^\[\]]*page\s+\d+[^\[\]]*)\]", reply or "", re.I):
        for report, page_str in re.findall(r"([a-zA-Z0-9\-]+),\s*page\s+(\d+)", bracket, re.I):
            if (report, int(page_str)) not in valid:
                bad.append(f"[{report}, page {page_str}]")
    return sorted(set(bad))
