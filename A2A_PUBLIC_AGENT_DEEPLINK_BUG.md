# Bug: Public A2A agent deep-links fail for non-admin users

**Date:** 2026-04-24
**Severity:** High — every public A2A agent is effectively unreachable via direct link for end users
**Reproduction example:** [askhr](https://your-rafeeq-instance.example.com/?focusedAgent=EXAMPLE_ID) (assistant_id `adb88a4d-d251-4765-9bef-348780f6e740`)

---

## Symptom

When a regular (non-admin) user opens a deep-link to a **public A2A agent** like:

```
https://your-rafeeq-instance.example.com/?focusedAgent=<assistant_id>&agentDiscovery=false&stickToAgent=false
```

- The greeting card never renders the agent's real name; it shows the placeholder **"Assistant"**.
- The chat appears stuck loading.
- The same agent works correctly when:
  - opened by an **admin** via the same link, OR
  - opened by any user via **Explore Agents → click agent**.

The agent is confirmed public (`metadata.public == "true"`).

---

## Root cause

The endpoint that serves single-agent details for A2A agents — `GET /registry/a2a/card` — only authorizes the caller as **admin or the owner**. It does **not** honor `public` visibility or `shared_users`, even though the simple-assistant equivalent does (`backend/services/simple_assistant_service.py::check_assistant_access`).

### Why the UI flow breaks

The frontend's `AgentService.getAgentDetails(assistantId)` (in `ui/src/services/agentService.ts`) does:

1. `GET /registry/simple-assistant/{id}` → for an A2A agent this returns **404** (not a simple assistant).
2. Fallback: `GET /registry/a2a/card?assistant_id=...`.

Step 2 was returning **404 "A2A agent not found or you don't have permission"** for any non-admin/non-owner caller, because of this code in `backend/routes/registry/a2a/get_a2a_card.py`:

```python
results = await agent_registry.get_agents(assistant_id=assistant_id)
agent = None
async for a in results:
    if user_is_admin or a.get("owner_id") == user_id:
        agent = a
    break

if not agent:
    return Response(..., status_code=404, ...)
```

Notice:

- No check for `metadata.public == "true"`.
- No check for `user_id in metadata.shared_users`.
- The collapsed 404 (rather than 403) hides "permission denied" from the UI.

### Downstream UI effects

`FocusedAgentGreeting` (`ui/src/components/thread/messages/FocusedAgentGreeting.tsx`) calls `agentStore.fetchAgentById()`, which translates HTTP status to:

- `403` → `"forbidden"` → toast "You don't have access" + clear `focusedAgent`.
- `404` → `"not_found"` → toast "Agent not found" + clear `focusedAgent`.

Because the backend returns **404 instead of 403** for a public agent the user *should* be able to see, the user sees "Agent not found" (or just the loading state, depending on timing) and the placeholder "Assistant" is rendered while the request is in flight. Meanwhile the stream submit references `current_agent: focusedAgent`, so the chat surfaces a stalled state.

Admins bypass the check entirely → no symptom for admins.
Explore Agents uses `GET /registry/agents/public` (which **does** filter by `public eq 'true'`) → no symptom there.

---

## Files involved

| File | Role |
|---|---|
| [backend/routes/registry/a2a/get_a2a_card.py](backend/routes/registry/a2a/get_a2a_card.py) | Buggy endpoint — owner/admin only |
| [backend/services/simple_assistant_service.py](backend/services/simple_assistant_service.py) | Reference impl: `check_assistant_access` (admin / owner / public / shared) |
| [backend/services/registry_service.py](backend/services/registry_service.py) | Search index already exposes `public` field and `metadata.shared_users` |
| [ui/src/services/agentService.ts](ui/src/services/agentService.ts) | `getAgentDetails` falls back from simple-assistant → a2a/card |
| [ui/src/stores/agentStore.ts](ui/src/stores/agentStore.ts) | `fetchAgentById` — maps 403/404 to forbidden/not_found |
| [ui/src/components/thread/messages/FocusedAgentGreeting.tsx](ui/src/components/thread/messages/FocusedAgentGreeting.tsx) | Renders greeting; clears focus on access denial |

---

## Proposed fix (already drafted in [get_a2a_card.py](backend/routes/registry/a2a/get_a2a_card.py))

Mirror `simple_assistant_service.check_assistant_access` and return proper status codes:

- **404** only when the assistant truly doesn't exist in the registry index.
- **403** when it exists but the caller is not admin / owner / public / in `shared_users`.
- **200** when admin OR owner OR `public == "true"` OR `user_id in shared_users`.

Pseudocode:

```python
candidate = first(await agent_registry.get_agents(assistant_id=assistant_id))
if not candidate:
    return 404  # truly missing

metadata = parse_metadata(candidate)
shared_users = metadata.get("shared_users", [])

is_public = candidate.get("public") == "true" or metadata.get("public") == "true"
is_owner  = candidate.get("owner_id") == user_id
is_shared = user_id in shared_users

if not (user_is_admin or is_owner or is_public or is_shared):
    return 403  # exists but denied

return 200, agent_card_payload
```

### Open follow-ups

1. **Group membership.** `metadata.shared_groups` is returned in the payload but not enforced — same TODO that already exists in `check_assistant_access` ("CWS groups not yet available"). Users with access only via a group will still get 403 until that helper exists. Consider tracking this in a separate ticket; behavior matches simple assistants today.
2. **Consider extracting `check_assistant_access`** out of `simple_assistant_service.py` into a shared helper (e.g. `services/access_control.py`) so simple-assistant and A2A paths cannot drift again. Right now the A2A endpoint duplicates the logic.
3. **Listing parity check.** Confirm `/registry/agents` (admin listing) and `/registry/agents/{user_id}` for A2A agents return public agents to non-owners as expected. The bug here was specifically the single-agent lookup endpoint, but it's worth a quick audit.
4. **UI loading-state cleanup.** When `onAccessDenied` fires while a stream submit is mid-flight referencing `focusedAgent`, the chat can momentarily look stuck. Once the backend returns the agent properly, this resolves on its own — but a guard in `Thread/index.tsx` to short-circuit submit when `fetchAgentById` returns a non-ok status would make the failure mode more graceful.

---

## How to verify the fix

1. As a **non-admin** user, hit `/registry/a2a/card?assistant_id=adb88a4d-d251-4765-9bef-348780f6e740` directly (curl with the user's bearer token). Expect **200** with `name: "AskHR"` (or current display name).
2. Open the deep-link in the browser. Expect:
   - The greeting renders the real agent name and greeting (not "Assistant").
   - First message submit succeeds and routes to the focused A2A agent.
3. As the same non-admin user, hit `/registry/a2a/card?assistant_id=<a private A2A agent you don't own>`. Expect **403** (not 404, not 200).
4. As any user, hit it with a bogus `assistant_id`. Expect **404**.

---

## Suggested owners

- **Backend:** registry team — fix `get_a2a_card.py`, optionally extract shared `check_agent_access` helper.
- **Frontend (optional polish):** chat/thread owner — add a guard in `Thread/index.tsx` so a focused-agent fetch failure cancels the in-flight stream submit cleanly.
