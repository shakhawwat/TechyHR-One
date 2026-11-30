# Async Lazy Loading Audit

## Audit Objective
Identify and resolve implicit eager/lazy loading accessing relationships on SQLAlchemy ORM objects during async serialization, particularly within response builders where `MissingGreenlet` errors can be triggered.

## Relationships Audited

### `backend/app/services/workspace.py`
- **Relationship:** `Message.sender`
  - **Risk:** High. Accessed in `_conversation_read` via `m.sender.full_name`.
  - **Query Loading Strategy:** Was missing in `_get_conversation()`.
  - **Fix:** Added `selectinload(Message.sender)` to the query in `_get_conversation()`.
  - **Test:** Added `test_workspace_loads_without_missing_greenlet` to ensure serialization succeeds for messages with and without a sender.

- **Relationship:** `TicketInternalNote.author`
  - **Risk:** High. Accessed in `_note_dict` via `author.full_name`.
  - **Query Loading Strategy:** Checked `_get_notes()`. It correctly implements `selectinload(TicketInternalNote.author)`.
  - **Fix:** None required.

- **Relationship:** `Customer.user`
  - **Risk:** High. Accessed in `_get_customer()`.
  - **Query Loading Strategy:** Checked `_get_customer()`. It correctly uses `.join(User)` and attaches `_ws_email` to the customer instance instead of exposing the relationship.
  - **Fix:** None required.

- **Relationship:** `Order.items`
  - **Risk:** Medium. Accessed during order serialization.
  - **Query Loading Strategy:** Checked `_get_latest_order()`. It uses `selectinload(Order.items)`.
  - **Fix:** None required.

- **Relationship:** `TicketAssignment.agent_profile` / `SupportAgentProfile.user`
  - **Risk:** High. Accessed for agent details in assignments.
  - **Query Loading Strategy:** Checked `_get_assignment()`. It correctly implements `selectinload(TicketAssignment.agent_profile).selectinload(SupportAgentProfile.user)`.
  - **Fix:** None required.

### `backend/app/repositories/`
- Verified that common repository methods fetching complex graphs (e.g., ticket dependencies) do not rely on implicit relationship traversal without `.options()` configurations.

### `backend/app/api/v1/tickets.py`
- Confirmed that standard list/read endpoints utilize schemas that rely solely on fields fetched via the repositories, ensuring no implicit DB I/O occurs within synchronous map steps.
