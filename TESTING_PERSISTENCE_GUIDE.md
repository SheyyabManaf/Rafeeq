# Testing the Persistence Toggle Feature

## Overview
This guide provides instructions for testing the agent persistence/routing system to verify that the `persist` toggle works correctly.

## Quick Summary of the Issue

The persistence toggle in the UI should control whether the system keeps using the same agent across multiple messages. The system tracks two key values:

1. **`current_agent`** (in state): The name of the currently active agent
2. **`persist`** (in config): Boolean flag to enable/disable persistence

## Files Created

### 1. Analysis Document
**File**: `ROUTING_PERSISTENCE_ANALYSIS.md`
- Comprehensive analysis of the system flow
- Explains UI → Backend → Core interaction
- Identifies potential issues
- Provides recommendations

### 2. Core Test Script
**File**: `core/test_routing_persistence.py`
- Tests the core routing logic directly
- Verifies `persist` and `current_agent` tracking
- Runs 4 test scenarios with detailed logging
- Outputs results to `core/test_reports/`

### 3. Integration Test Script
**File**: `core/test_ui_integration.py`
- Simulates UI behavior by making HTTP calls
- Tests end-to-end flow from API to Core
- Verifies state persistence across messages
- Outputs JSON reports to `core/test_reports/`

## Key Fix Applied

**File**: `core/utils/state.py`
- **Issue**: `persist` was incorrectly defined in the state
- **Fix**: Removed `persist` from state (it should only be in config)
- **Impact**: Clarifies that `persist` comes from config, not state

## Running the Tests

### Prerequisites

1. **Core service running**:
   ```bash
   cd core
   docker compose -f compose-local.yaml up core mysql -d
   ```

2. **Environment variables set**:
   ```bash
   export user_id="your_user_id"
   export CORE_URL="http://localhost:2024"
   export GRAPH_ID="agent"
   ```

### Test 1: Core Routing Logic (Direct)

This test runs the graph directly without HTTP:

```bash
cd core
python test_routing_persistence.py
```

**What it tests**:
- First message without persistence (should set `current_agent`)
- Multiple messages with persistence enabled (should keep same agent)
- Toggling persistence off (should allow routing to change)
- State value tracking throughout conversation

**Expected output**:
```
🚀 🚀 🚀 STARTING COMPREHENSIVE ROUTING PERSISTENCE TEST SUITE
...
TEST SUMMARY
============================================================
Total Tests: X
Passed: X ✓
Failed: 0 ✗
```

**Logs saved to**: `core/test_reports/routing_persistence_test_YYYYMMDD_HHMMSS.log`

### Test 2: UI Integration (API Calls)

This test simulates UI behavior using HTTP requests:

```bash
cd core
pip install httpx  # If not already installed
python test_ui_integration.py
```

**What it tests**:
- Sending messages via HTTP API with `persist=True`
- Sending messages via HTTP API with `persist=False`
- Verifying state is maintained between messages
- Thread state tracking

**Expected output**:
```
UI-TO-CORE INTEGRATION TEST SUITE
...
UI INTEGRATION TEST SUMMARY
============================================================
Total Tests: X
Passed: X ✓
Failed: 0 ✗
```

**Report saved to**: `core/test_reports/ui_integration_test_YYYYMMDD_HHMMSS.json`

### Test 3: Manual UI Testing

1. **Start all services**:
   ```bash
   # Terminal 1: Core
   cd core
   docker compose -f compose-local.yaml up core mysql -d
   
   # Terminal 2: Backend
   cd backend
   source .venv/bin/activate
   python -m uvicorn main:app --host 0.0.0.0 --port 8081 --reload
   
   # Terminal 3: UI
   cd ui
   pnpm dev
   ```

2. **Open browser**: http://localhost:5173

3. **Test persistence**:
   - Open user profile dropdown (top right)
   - Toggle "Agent Persistence" OFF
   - Send a message: "Tell me about data analysis"
   - Note which agent responds
   - Toggle "Agent Persistence" ON
   - Send another message: "Tell me more"
   - Verify the same agent responds (no re-routing)
   - Send another message: "And even more details"
   - Verify still the same agent

4. **Test toggle off**:
   - Keep persistence ON
   - Send: "Actually, tell me about research instead"
   - Toggle persistence OFF
   - Verify the system can now route to a different agent

5. **Monitor logs**:
   ```bash
   # Core logs
   docker compose -f compose-local.yaml logs core -f | grep "Persistence Debug"
   
   # Backend logs
   tail -f backend/backend.log
   ```

## What to Look For

### ✅ Success Indicators

In the logs, you should see:

1. **When persist=False**:
   ```
   SEARCH_AGENTS_NODE - Persistence Debug
   persist parameter from config: False
   current_agent from state: None (or agent name)
   Performing Azure Search for external agents...
   ```

2. **When persist=True with current_agent set**:
   ```
   SEARCH_AGENTS_NODE - Persistence Debug
   persist parameter from config: True
   current_agent from state: data_analyst (or other agent)
   ✓ PERSISTENCE ACTIVE: Keeping agent 'data_analyst', skipping Azure Search
   ```

3. **Supervisor routing with persistence**:
   ```
   SUPERVISOR_NODE - Persistence Debug
   persist parameter from config: True
   current_agent from state: data_analyst
   ✓ PERSISTENCE ROUTING: Directly routing to 'data_analyst' via tool_call
   ```

### ❌ Problem Indicators

1. **persist is always False**:
   ```
   persist parameter from config: False
   ```
   - **Issue**: UI not sending persist parameter correctly
   - **Fix**: Check `ui/src/components/thread/index.tsx` line 263, 286, 377

2. **current_agent is always None**:
   ```
   current_agent from state: None
   ```
   - **Issue**: Agent not being set after Azure Search
   - **Fix**: Check `core/utils/nodes.py` search_agents_node return value

3. **Persistence active but still searching**:
   ```
   persist parameter from config: True
   current_agent from state: data_analyst
   Performing Azure Search for external agents...
   ```
   - **Issue**: Logic not properly checking both conditions
   - **Fix**: Check the `if persist and current_agent:` condition

## Debugging Tips

### Enable More Detailed Logging

**In `core/utils/nodes.py`**, add this at the top of nodes:
```python
logger.debug(f"Full state: {state}")
logger.debug(f"Full config: {config}")
```

### Check Thread State

Use the LangGraph API to inspect state:
```bash
curl http://localhost:2024/threads/{thread_id}/state
```

### UI Console Logging

**In `ui/src/components/thread/index.tsx`**, add before stream.submit:
```typescript
console.log('[Persist Debug]', {
  stickToAgent,
  persist: stickToAgent ?? false,
  config: {
    configurable: {
      persist: stickToAgent ?? false
    }
  }
});
```

## Expected Behavior

### Scenario 1: Persistence OFF (Default)
```
User: "Tell me about data"
System: Routes to data_analyst (via Azure Search)

User: "Tell me about research"
System: Routes to deep_research (via Azure Search)
```

### Scenario 2: Persistence ON
```
User: "Tell me about data"
System: Routes to data_analyst (via Azure Search)

[Toggle persistence ON]

User: "Tell me more"
System: Uses data_analyst (skips Azure Search, direct routing)

User: "And even more"
System: Uses data_analyst (skips Azure Search, direct routing)
```

### Scenario 3: Toggle Persistence OFF Mid-Conversation
```
User: "Tell me about data"
System: Routes to data_analyst

[Toggle persistence ON]

User: "Tell me more"
System: Uses data_analyst (persisted)

[Toggle persistence OFF]

User: "Actually, tell me about vision"
System: Routes to vision_agent (via Azure Search, can change agents)
```

## Troubleshooting

### Test fails with "Import could not be resolved"

**Solution**: Install dependencies
```bash
cd core
pip install langchain-core langgraph httpx
```

### Core service not responding

**Solution**: Check Docker status
```bash
docker compose -f compose-local.yaml ps
docker compose -f compose-local.yaml logs core --tail=50
```

### UI toggle doesn't seem to work

1. Check browser console for errors
2. Verify the query parameter changes: Look at URL for `?stickToAgent=true`
3. Add console.log in UI code to verify state changes

### Agent never persists

1. Check if `current_agent` is being set:
   ```bash
   docker compose -f compose-local.yaml logs core | grep "current_agent"
   ```

2. Verify checkpointer is working (state should persist between messages)

3. Check if the thread_id stays the same across messages

## Files Reference

- **Analysis**: `/ROUTING_PERSISTENCE_ANALYSIS.md`
- **Core Test**: `/core/test_routing_persistence.py`
- **Integration Test**: `/core/test_ui_integration.py`
- **Test Reports**: `/core/test_reports/`
- **State Definition**: `/core/utils/state.py`
- **Node Logic**: `/core/utils/nodes.py`
- **UI Toggle**: `/ui/src/components/thread/history/UserProfileDropdown.tsx`
- **UI Submit**: `/ui/src/components/thread/index.tsx`

## Summary

The persistence toggle system is designed to:
1. Allow users to "stick" with a specific agent across multiple messages
2. Skip the Azure Search routing when persistence is enabled
3. Fall back to normal routing when persistence is disabled

The key values are:
- `persist` (in config) - controlled by UI toggle
- `current_agent` (in state) - tracks which agent is active

If the tests pass but UI doesn't work, the issue is likely in:
1. UI passing the persist parameter correctly
2. State being maintained across thread messages (checkpointer)
3. Network communication between UI → Backend → Core
