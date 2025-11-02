# Research Refactoring Plan

## Current Flow
1. Generate queries (sequential)
2. For each query: search (parallel), then for each result: extract+analyze (sequential)
3. Assess completeness
4. Generate report

## New Flow
1. Generate queries (sequential)
2. Search ALL queries (parallel) → get all URLs
3. Interleave URLs from all queries
4. Extract+analyze URLs in parallel (8 workers, interleaved)
5. Group results by query
6. Assess completeness
7. Generate report

## Data Structure Changes

### Source Event
```python
{
    "type": "source",
    "query_index": 0,  # NEW: which query this belongs to
    "query_text": "query string",  # NEW: the actual query
    "title": "...",
    "url": "...",
    "analysis": "...",
    "finding_count": 1,  # overall finding count
    "is_relevant": True,
    "is_error": False,  # NEW: track failures
    "error_message": ""  # NEW: error details
}
```

### Query Stats Event (NEW)
```python
{
    "type": "query_stats",
    "query_index": 0,
    "relevant_count": 5,
    "irrelevant_count": 3,
    "error_count": 1
}
```

## UI Changes
- Group sources under each query
- Show stats per query: "5 relevant / 3 not relevant / 1 failed"
- Toggle button to show/hide irrelevant sources
- Track and display API failures

## Implementation Steps
1. ✅ Add research_parallel_workers to settings
2. ⏳ Update backend ChatRequest model
3. ⏳ Refactor stream_research() in research.py
4. ⏳ Update research-ui.js to group by query
5. ⏳ Add query stats display
6. ⏳ Add toggle for irrelevant sources
