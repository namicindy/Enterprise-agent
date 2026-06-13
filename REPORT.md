# Architecture Report — Multi-Modal Enterprise Agent

## 1. System architecture

### 1.1 Overview

The system is composed of three pipelines that work together:

1. **Phase 1 — ETL pipeline**: ingests 10 SEC 10-K annual reports (Apple,
   Microsoft, Google, Amazon, Meta — fiscal years 2022 and 2023), cleans
   them, splits them into semantically coherent chunks, embeds each chunk
   with a local HuggingFace model, and stores the vectors with structured
   metadata in a Qdrant collection.
2. **Phase 2 — LangGraph agent**: a ReAct agent built with LangGraph that
   can call two tools — `sql_tool` (queries a SQLite database of financial
   figures) and `vector_search_tool` (semantic search over the Qdrant
   collection, with Pydantic-based metadata filtering).
3. **Phase 3 — FastAPI service**: wraps the agent in a REST API
   (`POST /ask`), logs the token cost of every agent run, and is
   containerized with Docker for deployment to Hugging Face Spaces.

### 1.2 Architecture diagram

```mermaid
flowchart TB
    subgraph Phase1["Phase 1 — ETL pipeline"]
        A["10 SEC 10-K reports<br/>(raw HTML/XBRL)"] --> B["Cleaning<br/>strip XBRL, page headers"]
        B --> C["Semantic chunking<br/>5346 chunks, ~800 chars"]
        C --> D["Embeddings<br/>all-MiniLM-L6-v2, 384d"]
        D --> E["Qdrant collection<br/>enterprise_docs"]
    end

    subgraph Phase2["Phase 2 — LangGraph agent"]
        F["User question"] --> G["Agent node<br/>Gemini 2.5 Flash"]
        G -->|tool call| H["sql_tool<br/>SQLite financial_data.db"]
        G -->|tool call| I["vector_search_tool<br/>Qdrant + Pydantic filters"]
        H --> G
        I --> G
        G -->|final answer| J["Response + token cost"]
    end

    subgraph Phase3["Phase 3 — Deployment"]
        K["FastAPI POST /ask"] --> Phase2
        K --> L["Docker container<br/>Hugging Face Spaces, port 7860"]
    end

    E -.-> I
```

### 1.3 Data flow for a combined question

For a question like *"What was Amazon's hardware revenue in 2023, and what
do their annual reports say about supply chain risks?"*, the agent:

1. Receives the question via `POST /ask`.
2. Decides it needs numerical data first and calls `sql_tool` with a
   `SELECT ... FROM revenues JOIN companies ...` query against
   `financial_data.db`.
3. Decides it also needs qualitative context and calls
   `vector_search_tool`. This tool uses a Pydantic model
   (`SearchFilters`) to extract `company_name="Amazon"` and `year=2023`
   from the question, converts the question to a 384-dimension embedding,
   and runs a filtered cosine-similarity search in Qdrant.
4. Combines both tool results into a single answer, citing both the
   database and the 10-K report as sources.
5. Returns the answer along with the token cost and duration.

---

## 2. RAGAS evaluation

Five test questions were sent to the deployed `/ask` endpoint, covering the
three query types required by the assignment. Each answer was **manually
graded** (as permitted by the assignment) on two criteria:

- **Faithfulness** (1-5): does the answer avoid hallucination and stay
  grounded in the data actually returned by the tools (the SQLite database
  and the Qdrant search results)?
- **Answer relevance** (1-5): does the answer directly and completely
  address the question asked?

### 2.1 Results

| # | Type | Question | Faithfulness | Answer relevance | Notes |
|---|------|----------|:---:|:---:|-------|
| 1 | SQL only | What was Apple's total revenue in 2023? | 5 | 5 | Correct sum over the four quarters in `revenues` ($385.7B). Matches the database exactly. |
| 2 | SQL only | Top 3 companies by net income in 2023? | 5 | 5 | Apple, Microsoft, Google in that order with correct figures, matching a `GROUP BY` + `ORDER BY` query on `revenues`. |
| 3 | Vector search only | What regulatory risks does Meta's 2023 report mention? | 5 | 5 | Cites the Digital Markets Act and general litigation risk, both genuinely present in `meta_2023.txt`. Source correctly attributed. |
| 4 | Vector search only | Apple supply chain risks related to Taiwan? | 4 | 4 | Correct content (outsourcing partners in Asia/Taiwan, U.S.–China tariff tensions), but the agent cited the **2022** report instead of 2023 — both years discuss this risk similarly, so the answer is still accurate, but the year filter was not applied as expected. Also the slowest query (40.6s), likely due to a less specific vector match requiring more agent iterations. |
| 5 | SQL + Vector search | Amazon hardware revenue 2023 + supply chain risks? | 4 | 4 | SQL part is correct ($15.4B, matches the four quarterly values in the database). The vector part is honest but thin: the agent explicitly says the retrieved passages don't detail supply-chain-specific risks beyond general regulatory mentions, rather than inventing content. Faithful, but less directly relevant than ideal. |

**Average Faithfulness: 4.6 / 5**
**Average Answer Relevance: 4.6 / 5**

### 2.2 Observations

- The agent **never fabricated numbers**: all SQL-derived figures match the
  `financial_data.db` contents exactly, and all qualitative claims map to
  real passages retrieved from the 10-K filings now stored in Qdrant
  (10/10 documents successfully indexed after fixing the Apple Inline-XBRL
  parsing issue described in section 4).
- The lowest-scoring case (#4) is a **metadata filtering** issue rather
  than a hallucination: the Pydantic-based year filter sometimes returns
  results from the adjacent fiscal year. This is a known limitation of the
  simple regex-based filter extraction (see section 4, "future work").
- Query #4's 40-second duration suggests the agent performed multiple
  reasoning iterations (likely re-querying Qdrant) before settling on an
  answer — worth investigating for latency optimization.

---

## 3. Cost analysis (FinOps)

All costs are computed from the Gemini 2.5 Flash `usage_metadata` returned
on every LLM call ($0.30 / million input tokens, $2.50 / million output
tokens), logged by `phase3_api/main.py` on every request.

### 3.1 Per-query costs (from `evaluation_results.json`)

| # | Type | Cost (USD) | Duration (s) |
|---|------|-----------:|-------------:|
| 1 | SQL only | $0.000961 | 5.44 |
| 2 | SQL only | $0.001717 | 8.39 |
| 3 | Vector search only | $0.001947 | 11.77 |
| 4 | Vector search only | $0.001477 | 40.64 |
| 5 | SQL + Vector search | $0.002358 | 8.95 |
| **Total (5 queries)** | | **$0.008460** | **75.19** |
| **Average per query** | | **$0.001692** | **15.04** |

### 3.2 Cost projections

| Metric | Value |
|--------|------:|
| Average cost per query | $0.001692 |
| **Estimated cost per 100 queries** | **$0.1692** |
| Estimated cost per 1,000 queries | $1.692 |
| Estimated cost per 10,000 queries | $16.92 |

### 3.3 Cost discussion

- Combined queries (#5) cost roughly **2.5x** a simple SQL-only query
  (#1), reflecting the extra LLM round-trip needed to reason about and
  call a second tool plus the larger context from the retrieved Qdrant
  passages.
- The local embedding model (`all-MiniLM-L6-v2`) runs on CPU at no API
  cost — only the Gemini LLM calls are billed. This keeps the marginal
  cost of vector search low compared to using a hosted embedding API.
- At **$0.17 per 100 queries**, the system would cost under **$2/month**
  for a workload of ~1,000 queries/day, which is well within the scope of
  free-tier cloud credits for a demo deployment.
- No GCP credits were used for this deployment: the system was deployed to
  **Hugging Face Spaces** (free tier) instead of Google Cloud Run, as
  documented in section 5.

---

## 4. Data engineering notes — the Apple Inline-XBRL issue

During Phase 1, 2 of the 10 reports (`apple_2022.txt`, `apple_2023.txt`)
were initially dropped by the cleaning pipeline (`document_cleaner.py`),
reducing the corpus to 8/10 documents and 4626 chunks.

**Root cause**: Apple's 10-K filings use *Inline XBRL*, which embeds a
large block of machine-readable taxonomy tags
(`http://fasb.org/us-gaap/2023#...`) directly inline with the narrative
text, with almost no line breaks. As a result, page-footer markers like
`"Apple Inc. | 2023 Form 10-K | 5"` ended up **inside** the same giant line
as the actual Item 1/1A business and risk-factor text. The original
`remove_page_headers_footers()` function matched and deleted entire lines
containing such a footer — which deleted nearly the entire document.

**Fix**: `remove_xbrl_artifacts()` was extended to strip full
`fasb.org`/`sec.gov`/`xbrl` taxonomy URLs, and
`remove_page_headers_footers()` now first removes *inline* footer markers
(replacing them with newlines) before evaluating whole lines — preserving
the surrounding narrative text instead of discarding it.

After the fix, all 10 documents were processed successfully (5346 chunks
total, up from 4626), and Apple-specific questions (#4 in the evaluation)
returned correctly grounded answers.

**Future work**:
- Improve the Pydantic-based year filter in `extract_filters_from_question`
  (currently regex-based) using an LLM-based extractor (e.g. Instructor)
  for more reliable `company_name`/`year` matching, addressing the
  observation in section 2.2.
- Investigate the 40s latency on query #4 — likely caused by repeated
  Qdrant searches with no matching year filter.

---

## 5. Deployment

- **Containerization**: a single `Dockerfile` packages Qdrant (binary),
  the SQLite database, the ETL pipeline, and the FastAPI app together.
  `phase3_api/start.sh` orchestrates startup: launches Qdrant, waits for
  it to be ready, creates the SQL database if missing, runs the ETL
  pipeline if the Qdrant collection is empty, then starts FastAPI on port
  7860 (the port expected by Hugging Face Spaces).
- **Platform**: deployed to **Hugging Face Spaces** (Docker SDK) as a free
  alternative to Google Cloud Run, since no GCP account with free credits
  was available for this project.
- **Secrets**: `GOOGLE_API_KEY` is configured via the Space's
  "Variables and secrets" panel and never committed to the repository
  (see `.gitignore` and `.env.example`).

---

## 6. Team

- YETGWE TANKEU Naomi
- GUILAVOGUI Henry Pamphil 
