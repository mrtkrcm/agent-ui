# Frontend State Persistence Plan

## Goal
Make the application behave like Jupyter Notebook:
1. Starting the server also serves the frontend at `localhost:8000`
2. All frontend state is persisted to disk
3. Restarting the server restores the full UI state

## Current State Analysis

### Backend (main.py)
- Already has file-based settings persistence (`settings.json`)
- Has in-memory state for:
  - `SANDBOXES`: E2B sandbox instances (not persistable)
  - `MESSAGE_HISTORY`: Debug history per tab
  - `CONVERSATION_HISTORY`: Chat history per tab (only for command center)

### Frontend (script.js)
- State that needs persistence:
  - `tabCounter`: Next tab ID
  - `activeTabId`: Currently active tab
  - `notebookCounters`: Counters for each notebook type (agent, code, research, chat)
  - All open tabs (their type, title, tab ID)
  - All messages in each tab (user + assistant messages with HTML content)
  - Action widgets and their states

## Architecture Decisions

### Option A: Backend-Centric (Recommended)
Store all state in a single JSON file managed by the backend.

**Pros:**
- Single source of truth
- Works across browser refreshes/restarts
- State file can be version controlled or backed up
- Similar to how Jupyter stores `.ipynb` files

**Cons:**
- Need to serialize/deserialize HTML content
- More API calls

### Option B: Frontend LocalStorage + Backend Sync
Frontend manages state in localStorage, backend syncs periodically.

**Pros:**
- Faster UI updates

**Cons:**
- State can diverge
- Not portable across machines/browsers

### Decision: **Option A - Backend-Centric**

## Data Model

### State File: `workspace.json`
```json
{
  "version": 1,
  "tabCounter": 5,
  "activeTabId": 2,
  "notebookCounters": {
    "agent": 0,
    "code": 2,
    "research": 1,
    "chat": 1
  },
  "tabs": [
    {
      "id": 0,
      "type": "command-center",
      "title": "COMMAND",
      "messages": [
        {
          "role": "user",
          "content": "Research AI safety"
        },
        {
          "role": "assistant",
          "content": "<div class='assistant-content'>...</div>",
          "actionWidget": { "type": "research", "query": "...", "status": "done" }
        }
      ]
    },
    {
      "id": 2,
      "type": "code",
      "title": "DATA ANALYSIS",
      "messages": [...]
    }
  ]
}
```

## Implementation Plan

### Phase 1: Backend - Static File Serving
1. Add static file serving to FastAPI to serve frontend at `/`
2. Serve `index.html`, `script.js`, `style.css`, `research-ui.js`
3. Test that `python backend/main.py` serves the full app

### Phase 2: Backend - State API
1. Create `workspace.json` file model
2. Add API endpoints:
   - `GET /api/workspace` - Load full state
   - `POST /api/workspace` - Save full state
   - `PATCH /api/workspace/tab/{tab_id}` - Update single tab (optimization)
3. Initialize empty workspace if file doesn't exist

### Phase 3: Frontend - State Loading
1. On page load, call `GET /api/workspace`
2. Restore tabs from saved state:
   - Recreate tab elements
   - Recreate content containers with messages
   - Restore counters and activeTabId
3. If no state exists, show default welcome screen

### Phase 4: Frontend - State Saving
1. Create `saveWorkspace()` function
2. Call it after:
   - Creating a new tab
   - Closing a tab
   - After each message exchange completes
   - Switching tabs (for activeTabId)
3. Debounce saves to avoid excessive writes

### Phase 5: Message Serialization
1. For user messages: Store plain text
2. For assistant messages: Store the processed HTML content
3. For action widgets: Store structured data separately
4. Handle code cells, research reports specially

## API Endpoints (New)

```
GET  /api/workspace          - Load workspace state
POST /api/workspace          - Save workspace state
POST /api/workspace/clear    - Clear workspace (start fresh)
```

## File Structure After Implementation

```
jupyter-assistant/
├── backend/
│   └── main.py              # Updated with static serving
├── workspace.json           # NEW: Persistent state
├── settings.json            # Existing: User settings
├── index.html
├── script.js                # Updated with persistence
├── style.css
└── research-ui.js
```

## Migration Notes
- First load with no `workspace.json` creates empty state
- Settings remain in `settings.json` (already working)
- Sandbox state is NOT persisted (recreated on demand)

## Testing Plan
1. Start server, create some tabs and messages
2. Refresh page - verify state restored
3. Stop server, restart - verify state restored
4. Test edge cases: empty state, corrupted file

## Future Enhancements (Not in scope)
- Multiple workspaces
- Export/import workspaces
- Workspace history/undo
- Collaborative editing
