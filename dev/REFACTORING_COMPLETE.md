# Research Refactoring Complete!

## Summary of Changes

All files have been completely refactored to implement the new research logic with parallel processing, interleaved results, query grouping, and statistics tracking.

## Backend Changes

### 1. main.py
- Added `research_parallel_workers` to `ChatRequest` model
- Updated `stream_research_notebook()` to accept and pass parallel_workers parameter (default: 8)
- Passes parallel_workers through to `stream_research()`

### 2. research.py (Complete Rewrite)
**New Flow:**
1. Generate queries (sequential)
2. Search ALL queries in parallel (3 workers)
3. **Interleave** URLs from all queries (round-robin)
4. **Process URLs in parallel** (configurable workers, default 8)
   - Each worker: extract_content() + analyze_content()
5. Track stats per query (relevant/irrelevant/error)
6. Stream results grouped by query
7. Assess completeness
8. Generate final report

**New Event Types:**
- `source` event now includes:
  - `query_index`: which query this belongs to
  - `query_text`: the actual query
  - `is_error`: boolean for failed extractions
  - `error_message`: error details

- `query_stats` event (NEW):
  - `query_index`: which query
  - `relevant_count`: # of relevant sources
  - `irrelevant_count`: # of irrelevant sources
  - `error_count`: # of failed requests

## Frontend Changes

### 3. index.html
- Added "RESEARCH PARALLEL WORKERS" setting field
- Type: number input (1-20)
- Default placeholder: 8

### 4. script.js
- Added `researchParallelWorkers` to settings object
- Sends `research_parallel_workers` in API requests
- Updated source event handler to pass full data object
- Added `query_stats` event handler

### 5. research-ui.js (Complete Rewrite)
**New Structure:**
- Maintains `queryData` object: `query_index -> {query, sources[], stats{}}`
- Creates query groups with headers showing query text and stats
- Sources are grouped under their respective queries
- **Toggle button** to show/hide irrelevant sources
- Sources display status icons: ✓ (relevant), ○ (irrelevant), ✗ (error)

**Key Functions:**
- `createQueriesMessage()`: Creates query group structure
- `createSourceMessage()`: Adds source to appropriate query group
- `updateQueryStats()`: Updates stats display per query
- `renderQuerySources()`: Re-renders sources based on toggle state
- `toggleIrrelevantSources()`: Global toggle for showing/hiding irrelevant

### 6. style.css
**New Styles:**
- `.toggle-irrelevant-btn`: Button in research header
- `.query-group`: Container for each query and its sources
- `.query-header`: Query text + stats display
- `.query-stats`: Live stats (X relevant / Y not relevant / Z failed)
- `.query-sources`: Container for sources under query
- `.source-status-icon`: Icons with color coding
- `.research-source.error`: Red background for failed requests
- `.no-sources`: Message when no sources to display

## New Features

### 1. Parallel Processing
- Configurable parallel workers (default: 8)
- Interleaved URL processing ensures progress across all queries
- Much faster than sequential processing

### 2. Query Grouping
- Sources are visually grouped under their originating query
- Makes it clear which query found which information
- Helps understand coverage

### 3. Statistics Tracking
- Per-query stats: relevant / not relevant / failed
- Live updates as sources are processed
- Green color for queries with relevant sources

### 4. Error Tracking
- Failed API calls are tracked and displayed
- Separate count in stats
- Red error indicator (✗) on failed sources
- Error messages preserved

### 5. Toggle for Irrelevant Sources
- Button in research header
- Default: hide irrelevant sources
- Click to show all sources including irrelevant
- Re-renders all query groups on toggle

## Diagram: New Parallel Flow

```
Research Flow - NEW (Parallel & Interleaved)
============================================

ITERATION 1:
│
├─ Generate Queries (Sequential - Main Model)
│  └─ Returns: ["query1", "query2", "query3"]
│
├─ Web Search (PARALLEL - 3 workers) ⚡
│  ├─ search_web(query1) ──┐
│  ├─ search_web(query2) ──┼─→ All results collected
│  └─ search_web(query3) ──┘
│     Results grouped by query_index
│
├─ Interleave URLs (Round-robin from all queries)
│  [query1_url1, query2_url1, query3_url1,
│   query1_url2, query2_url2, query3_url2, ...]
│
├─ Process URLs (PARALLEL - 8 workers) ⚡⚡⚡
│  Worker 1: extract + analyze (query1_url1)
│  Worker 2: extract + analyze (query2_url1)
│  Worker 3: extract + analyze (query3_url1)
│  Worker 4: extract + analyze (query1_url2)
│  Worker 5: extract + analyze (query2_url2)
│  ...
│  │
│  └─ As each completes:
│     ├─ Emit "source" event with query_index
│     ├─ Update query stats
│     └─ Emit "query_stats" event
│
├─ Assess Completeness (Sequential - Main Model)
│
└─ If not sufficient → ITERATION 2

FINAL REPORT (Sequential - Main Model)


PERFORMANCE:
- Search phase: 3x faster (parallel searches)
- Analysis phase: 8x faster (8 parallel workers)
- Interleaving ensures balanced progress across queries
```

## Testing Checklist

- [ ] Settings page loads with new parallel workers field
- [ ] Settings save/load correctly
- [ ] Research creates single container with toggle button
- [ ] Queries are grouped with headers
- [ ] Sources appear under correct query
- [ ] Stats update live (X relevant / Y not relevant / Z failed)
- [ ] Toggle button works (show/hide irrelevant)
- [ ] Relevant sources show ✓ icon
- [ ] Irrelevant sources show ○ icon and are hidden by default
- [ ] Failed sources show ✗ icon and count in stats
- [ ] Final report appears below research container
- [ ] Report markdown renders correctly (tables, headings, etc.)
- [ ] Result appears in command center action widget

## Performance Expectations

With 3 queries × 5 URLs per query = 15 URLs:

**Old (Sequential):**
- Search: ~3 seconds per query × 3 = 9s
- Analysis: ~2 seconds per URL × 15 = 30s
- **Total: ~39 seconds**

**New (Parallel with 8 workers):**
- Search: ~3 seconds (all parallel) = 3s
- Analysis: ~2 seconds × 2 batches (15/8) = 4s
- **Total: ~7 seconds**

**Speedup: ~5.5x faster!**
