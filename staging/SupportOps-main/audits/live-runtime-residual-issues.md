# Live Runtime Defect Audit and Critical Flow Repair

## Issue A: Attachment upload failure
**Status**: Resolved
**Description**: Both customer and agent interfaces display "Failed to upload attachment." when attempting to upload a file.
**Findings**: The frontend was using a non-existent `/customer/storage/upload` endpoint for customers. Unified to `/storage/upload`.

## Issue B: Typing indicator event flooding
**Status**: Resolved
**Description**: The network tab shows `POST /staff/tickets/{ticket_id}/typing` firing on every single keypress without debounce.
**Findings**: Added a 1000ms debounce to `handleTypingChange` in both customer and staff ticket view pages.

## Issue C: Agent assignment 422/409 errors
**Status**: Resolved
**Description**: Attempting to preview or assign an agent returns 422 Unprocessable Entity or 409 Conflict.
**Findings**: The backend preview endpoint raised `BusinessRuleError` causing 422. It now catches it and returns 200 OK with an `error` string. The frontend now correctly renders this inline.

## Issue D: Author mismatch on sync
**Status**: Resolved
**Description**: Polling sync replaces the current user's name with "Unknown" or the wrong ID temporarily.
**Findings**: The internal note creation endpoint was returning "Unknown" because `author` was not eager-loaded on creation. Set the `author` field explicitly to `actor` before returning.

## Issue E: Order history parity
**Status**: Unresolved
**Description**: The customer sees one list of past orders, but the agent dashboard shows a different list for the same customer.
**Findings**: Pending live investigation.

## Issue F: Subject line truncation
**Status**: Unresolved
**Description**: Long ticket subjects break the header layout instead of truncating with an ellipsis.
**Findings**: Pending live investigation.

## Issue G: Layout overflow
**Status**: Unresolved
**Description**: The main dashboard has horizontal scrolling on standard desktop resolutions.
**Findings**: Pending live investigation.

## Issue H: Dark mode flash
**Status**: Unresolved
**Description**: Hard-refreshing the page in dark mode flashes white before applying the dark theme.
**Findings**: Pending live investigation.

## Issue I: Recommendation safety
**Status**: Unresolved
**Description**: Agents can see raw system prompts in the AI recommendation preview if the AI fails to parse the response.
**Findings**: Pending live investigation.

## Issue J: JSON visibility
**Status**: Unresolved
**Description**: The UI renders raw JSON objects instead of formatted text for some metadata fields.
**Findings**: Pending live investigation.

## Issue K: Dev indicator suppression
**Status**: Unresolved
**Description**: The Next.js development indicator is visible in production builds.
**Findings**: Pending live investigation.

## Issue L: Safe-reply field
**Status**: Unresolved
**Description**: The safe-reply field is present in the agent composer but should only be in the customer composer.
**Findings**: Pending live investigation.
