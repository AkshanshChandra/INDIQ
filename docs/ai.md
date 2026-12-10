# INDIQ Intelligence and Report Studio

Two features built on Google Gemini and INDIQ's own database:

* **INDIQ Intelligence** (`/intelligence`): a conversational data analyst. It answers questions about India's economy,
  labour, industry, household conditions, poverty, census demographics, rainfall and air quality, using only data
  INDIQ stores, and shows charts, tables, maps and sources under every answer.
* **Report Studio** (`/reports`): turns a natural-language request into a planned, branded PDF report with charts,
  maps, comparisons, limitations and sources, generated in the background.

Both use **one analytical engine**: a fixed set of controlled data tools (`backend/app/ai/tools.py`).

## Architecture

```
browser ──SSE──▶ POST /api/v1/ai/chat/stream ──▶ agent loop (app/ai/agent.py)
                                                  │  Gemini (google-genai SDK) proposes tool calls
                                                  ▼
                                         controlled tools (app/ai/tools.py) ──▶ existing services ──▶ PostgreSQL (READ ONLY tx)
                                                  │  data + sources + charts/maps/tables
                                                  ▼
                                         answer ─▶ figure check (app/ai/grounding.py) ─▶ saved with sources

browser ──▶ POST /api/v1/reports/plan ──▶ planner (Gemini structured output or rules) ──▶ resolved plan (no AI)
browser ──▶ POST /api/v1/reports ──▶ report_jobs queue ──▶ worker thread (app/reports/runner.py)
             retrieve via the same tools ─▶ analyse (Python) ─▶ narrative (Gemini, figure-checked, or data-only)
             ─▶ charts and maps (matplotlib) ─▶ PDF (ReportLab) ─▶ stored file, downloadable by its owner
```

| Module | Role |
|---|---|
| `app/ai/llm.py` | Provider-neutral interface (`LLMProvider`, turns, tool calls), `AIError`, and `ScriptedProvider` for tests |
| `app/ai/gemini_client.py` | Gemini implementation: timeouts, retries, error mapping, function declarations, streaming, structured output |
| `app/ai/tools.py` | The data tools: validation, read-only queries through existing services, citations, artifacts |
| `app/ai/readonly.py` | Read-only, time-limited database sessions for tools |
| `app/ai/agent.py` | Bounded tool-use loop, follow-up suggestions |
| `app/ai/grounding.py` | Figure check: are the numbers in generated text traceable to retrieved data? |
| `app/ai/conversation_service.py` | Ownership, limits, history and memory, persistence, the streamed chat flow |
| `app/reports/*` | Planner, analysis, writer, charts, PDF, runner, service |

To use another provider, implement `LLMProvider` (two methods: `stream_turn`, `generate_json`) and return it from
`get_provider()`. Nothing else depends on Gemini.

## Gemini configuration

| Variable | Default | Meaning |
|---|---|---|
| `GEMINI_API_KEY` | empty | Server-side only. Empty: the analyst is disabled (`/ai/status` says so) and Report Studio writes data-only reports. |
| `GEMINI_MODEL` | `gemini-3.8-flash` | Any current Gemini model with function calling and structured output. Google lists stable models at <https://ai.google.dev/gemini-api/docs/models>; `gemini-3.5-flash-lite` is a cheaper alternative. |
| `GEMINI_TIMEOUT_SECONDS` | 60 | Per request (passed to the SDK in milliseconds). |
| `GEMINI_MAX_RETRIES` | 3 | SDK retries for 408, 429 and 5xx with exponential back-off. |
| `AI_MAX_TOOL_STEPS` | 8 | Model turns per answer; the last turn must answer with what was retrieved. |
| `AI_DATABASE_URL` | empty | Optional dedicated read-only role (below). |
| `AI_STATEMENT_TIMEOUT_MS` | 8000 | Statement timeout for tool queries. |
| `AI_MESSAGES_PER_HOUR` | 30 | Per browser (and 3× per IP address). `0` disables the limit. |
| `REPORTS_PER_DAY` | 10 | Per browser (3× per IP). At most 3 reports in progress per browser. |
| `REPORTS_DIR`, `REPORT_RETENTION_DAYS` | `data/reports`, 30 | Where PDFs are stored and how long they are kept. |

SDK: `google-genai` (3.x). Automatic function calling is **disabled**: the model can only request a tool; INDIQ
validates the arguments and runs it. Model turns are replayed exactly as the SDK returned them within a request, which
preserves Gemini thought signatures across tool calls. Errors are mapped to `ai_auth`, `ai_quota`, `ai_rate_limited`,
`ai_timeout`, `ai_unavailable`, `ai_model`, `ai_blocked` and `ai_bad_response`; the API key and prompts are never
logged (logs record the model, tool names, token counts and error codes).

## Data tools

| Tool | What it returns |
|---|---|
| `search_regions` | Region ids for India, states/UTs, districts and monitoring cities |
| `list_indicators` | Indicators INDIQ stores, the levels that actually have values, first and latest periods, and what is *not* stored |
| `get_dataset_metadata` | Publisher, source URL, licence, update frequency, last ingestion, stored version, methodology, caveats |
| `get_region_profile` | Latest value of every economic, labour, household, poverty and census indicator for a region, with period, rank, nature, and what is unavailable at that level |
| `get_time_series` | History for one region and indicator, with change, % change, CAGR (annual series) and linear trend, calculated by INDIQ |
| `rank_regions` | Ranking of states, districts (optionally within one state) or cities for one period, with mean, median, spread and coverage; bar chart and map. Air quality: mean of station readings over a window. |
| `compare_regions` | 2–8 regions × 1–4 indicators using INDIQ's comparability rules (levels, base years, totals, common periods): `ok`, `caution` or `blocked` |
| `find_outliers` | Regions outside Tukey fences for one indicator and period |
| `analyse_relationship` | Pearson and Spearman correlation across states or districts (at least 6), with a scatter plot and an explicit association-not-causation caveat |

Only data INDIQ stores is offered. Notably **not** available: district domestic product, crop production volumes, and
air quality before INDIQ began polling CPCB. The tools say so instead of substituting other figures.

Every tool validates its arguments against a JSON schema and again in code (ids must exist, levels must have data,
dates must parse and be ordered, lists are bounded, unknown arguments are rejected), caps result sizes, and returns
source records: dataset, publisher, source URL, licence, periods, coverage, value kinds, last update and stored
version number. Charts, tables and maps (`artifacts`) are built from the returned rows only.

## Security

* **No SQL from the model.** Tools call fixed functions and parameterised queries; the model cannot name tables or columns.
* **Read-only at the database level.** Every tool transaction starts with `SET TRANSACTION READ ONLY` and a statement
  timeout, so PostgreSQL rejects any write. Optionally use a dedicated role as well:

  ```sql
  CREATE ROLE indiq_ai LOGIN PASSWORD '...';
  GRANT CONNECT ON DATABASE civicpulse TO indiq_ai;
  GRANT USAGE ON SCHEMA public TO indiq_ai;
  GRANT SELECT ON regions, geographic_boundaries, monitoring_stations, datasets, dataset_sources, dataset_versions,
                  indicators, indicator_categories, dataset_records, insights TO indiq_ai;
  ALTER ROLE indiq_ai SET default_transaction_read_only = on;
  ```
  and set `AI_DATABASE_URL=postgresql+psycopg://indiq_ai:...@db:5432/civicpulse`.
* **Ownership.** There are no user accounts. The web app keeps a random client id in the browser and sends it as
  `X-INDIQ-Client`; the server stores only its SHA-256 hash. Every conversation and report query is filtered by it, so a
  browser can only see, download or delete its own. Clearing site data starts a new, empty history.
* **Limits.** Per-browser and per-IP limits on messages, plans and reports; bounded message length (2,000 characters),
  tool steps, tool calls per step, regions and indicators per request.
* **Output.** Answers are rendered with a Markdown renderer that never injects HTML; links are allowed only to http(s).
  AI and report responses are `Cache-Control: private, no-store` and `X-Robots-Tag: noindex`.

## Answers, sources and the figure check

The system prompt requires: data only from tool results; each figure with its period and nature (official estimate,
survey estimate, census count, observed measurement, or calculated by INDIQ); blocked comparisons explained, not
presented; correlation never stated as causation; station-based air quality described as station means.

The tool layer enforces what it can independently of the prompt. After each answer, every number in the text is
matched against the values the tools returned, allowing normal roundings and unit conversions (₹ crore to lakh
crore, one decimal place). Unmatched figures are shown to the user under the answer. Each answer has a collapsible
**Sources and methodology** panel listing datasets (linked to their INDIQ passport and original source), publishers,
periods, coverage, value kinds, stored versions, the tools used and the figure-check result. Sources are stored per
message (`ai_message_sources`).

Conversation memory: the last 10 messages are sent as history; regions and indicators used so far are stored on the
conversation and given to the model, so "now compare their agriculture" resolves without asking again; older turns are
summarised (structured output) once a conversation passes 16 messages.

## Report Studio workflow

1. **Understand the request.** Gemini parses it into a fixed JSON schema (title, regions, report type, depth, years);
   without Gemini, rules find state names, keywords and years. Explicit choices in the form always win.
2. **Plan.** Deterministic resolution: regions through the same search as the analyst; template indicators kept only
   where data exists for the needed level (others listed as missing); sections chosen by depth. The plan is shown before
   anything is generated, the user can remove indicators and sections, and the server re-resolves it on submission.
3. **Retrieve** through the same tools (`get_time_series`, `rank_regions`, `compare_regions`).
4. **Analyse** in Python: changes, CAGR, trends, ranks (with their own period), distributions.
5. **Write.** Gemini drafts the narrative as structured output from the computed facts only; every sentence with an
   untraceable figure is removed and the count is printed in *Data limitations*. If Gemini is not configured or fails,
   a data-only writer produces factual sentences from the same facts and the report says so.
6. **Charts and maps** with matplotlib: time series (true time axis for hourly data, with gaps shown), ranked bars with
   the report's regions highlighted, choropleth maps from INDIQ's boundaries.
7. **PDF** with ReportLab: cover, contents (standard and detailed), numbered sections, key-indicators table, charts with
   captions, wrapped tables with repeating headers, comparison table, limitations, sources with links and versions,
   methodology, running header and "Page X of Y" footer.
8. **Store and deliver.** Written atomically to `REPORTS_DIR`, recorded with its datasets (`report_dataset_refs`),
   downloadable by its owner until `REPORT_RETENTION_DAYS`, then deleted (the record stays, marked expired).

Stages shown in the UI are written by the worker as each one starts: understanding request, identifying datasets,
retrieving data, performing analysis, preparing report, generating charts, creating PDF, ready for download. Jobs run in
the existing worker process (a dedicated thread, so a long ingestion never blocks reports), are claimed with
`FOR UPDATE SKIP LOCKED`, are retried once on transient errors, and can be cancelled (between stages).

Report types: executive summary, standard analytical, detailed research, regional comparison, economic,
environmental, development and agriculture; depths: summary, standard, detailed.

## API

All endpoints need `X-INDIQ-Client`. Errors use the usual `{"error": {"code", "message"}}` shape.

| Method and path | Purpose |
|---|---|
| `GET /api/v1/ai/status` | Enabled, model, tools, limits |
| `POST /api/v1/ai/chat/stream` | `{conversation_id?, message, regenerate?}` → Server-Sent Events: `conversation`, `delta`, `reset`, `tool`, `done` (the saved message) or `error` |
| `POST /api/v1/ai/chat` | Same, as one JSON response |
| `GET /api/v1/ai/conversations?q=` | Your conversations (search by title or content) |
| `POST /api/v1/ai/conversations` | Create an empty conversation |
| `GET /api/v1/ai/conversations/{id}` | Messages with artifacts, sources, follow-ups and the figure check |
| `DELETE /api/v1/ai/conversations/{id}` | Delete |
| `DELETE /api/v1/ai/conversations/{id}/messages` | Clear messages |
| `GET /api/v1/reports/options` | Report types, depths, stages, retention |
| `POST /api/v1/reports/plan` | Request and options → plan (nothing is generated) |
| `POST /api/v1/reports` | `{plan}` or `{options}` → queued report (202) |
| `GET /api/v1/reports`, `GET /api/v1/reports/{id}` | Your reports; one report with its plan |
| `GET /api/v1/reports/{id}/status` | Status and stages |
| `POST /api/v1/reports/{id}/cancel` | Cancel (queued: immediately; running: at the next stage) |
| `GET /api/v1/reports/{id}/download?inline=` | The PDF (409 not ready, 410 expired) |
| `DELETE /api/v1/reports/{id}` | Delete the report and its file |

Behind nginx, `/api/v1/ai/` is proxied without buffering and with a 300 s read timeout so answers stream.

## Testing

Automated tests never call Gemini: `ScriptedProvider` replays model turns and JSON, and the SDK client is mocked for
the Gemini-specific tests (`tests/test_ai.py`, `tests/test_reports.py`). Optional live tests make a few small paid calls:

```bash
RUN_LIVE_AI=1 LIVE_GEMINI_API_KEY=... LIVE_GEMINI_MODEL=gemini-3.8-flash pytest tests/test_ai_live.py
```

## Known limitations

* The integration has been tested with mocked and scripted model responses. Behaviour with the production Gemini model
  (tool selection, answer quality, latency, cost) must be checked with a real key; see the live tests above.
* The figure check catches untraceable numbers, not wrong reasoning; answers can still misread data. Users are told to
  check the sources.
* Air-quality history starts when INDIQ began polling CPCB, so long air-quality windows cannot be covered.
* Conversations and reports are tied to one browser (no accounts); they do not sync across devices.
* PDF fonts are DejaVu Sans (for the ₹ glyph and reliable embedding), not the web app's Geist.
