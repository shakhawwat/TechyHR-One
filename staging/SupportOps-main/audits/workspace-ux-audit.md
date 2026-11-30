# SupportOps AI Workspace UX Audit

Date: 2026-07-27

## Current Workspace Strengths

- Conversation remains centered and uses shared chat components.
- Customer/order context, internal notes, AI assistance, permissions, assignment, approval, and notifications are separated into panels.
- Composer remains visible in the verified live geometry from the recovery baseline.
- Internal notes are separate from customer-visible conversation history.
- Technical reasoning is collapsible.

## Fixes Applied In This Slice

- Replaced generic “Initiate Action” alert button with a state-aware next-action panel.
- Replaced fake ERP order alert with a clear explanation that full ERP linking is not connected locally.
- Preserved the existing visual identity and improved product clarity without adding a new visual system.

## Slice 2 AI Assistance UX

- Ranked suggestions now render inside the AI Assistance panel when the backend provides them.
- Each suggestion shows label, recommended marker, confidence, approval requirement, customer-safe draft, and recommended human action.
- Evidence/provider/fallback details are progressively disclosed behind a “Show evidence” control.
- “Insert draft” copies only the customer-safe reply into the composer and never sends automatically.
- Attachment-related suggestions show a staff-facing notice that the attachment is available for human review and AI has not inspected its contents.
- Backend drafting now rejects redundant known-fact questions and unsupported future-action promises before suggestions can be shown to staff. A live qwen2.5:7b smoke produced an unsupported monitoring promise and correctly fell back to deterministic customer-safe copy.

## Required Viewport Audit

Previous recovery evidence verified desktop, mobile, dark mode, and 125% zoom with 0px horizontal overflow for ticket `76f695e3-04bf-4438-82da-5c8ad60e2de7`.

This product-completion phase still needs fresh before/after screenshots at:

- 1920x1080
- 1440x900
- 1366x768
- 1280x720
- 390x844
- 125% browser zoom
- light mode
- dark mode

## Remaining UX Gaps

- AI assistance now exposes ranked suggestions and rejects several unsafe draft classes, but the full 20-scenario quality and live screenshot review remain incomplete.
- Assignment and approval actions need complete mutation UX.
- Keyboard-only and screen-reader focus order still need a full manual pass.
- Long filename and multi-attachment stress states need live verification.
