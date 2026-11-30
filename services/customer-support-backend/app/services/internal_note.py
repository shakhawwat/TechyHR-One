"""TicketInternalNoteService — staff-only internal notes for support tickets.

Notes are never exposed to customers and are stored separately from the
customer-visible Message table.  Creating or updating a note:

  - records a trace event in the ticket timeline
  - marks the conversation summary stale (if a conversation exists)
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import BusinessRuleError, ResourceNotFoundError
from app.models.ticket import Ticket
from app.models.ticket_internal_note import TicketInternalNote
from app.models.tenant import TenantMembershipRole
from app.models.user import User
from app.services.conversation_memory import ConversationMemoryService


class TicketInternalNoteService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ------------------------------------------------------------------
    # Authorization helpers
    # ------------------------------------------------------------------

    async def _get_ticket(self, ticket_id: uuid.UUID) -> Ticket:
        ticket = await self.session.get(Ticket, ticket_id)
        if ticket is None:
            raise ResourceNotFoundError("Ticket not found.")
        return ticket

    def _assert_note_access(
        self,
        user: User,
        ticket: Ticket,
        role: TenantMembershipRole,
    ) -> None:
        """Raise if user may not read/write notes on this ticket."""
        if role == TenantMembershipRole.CUSTOMER:
            raise BusinessRuleError("Customers cannot access internal notes.")
        if role == TenantMembershipRole.SUPPORT_AGENT:
            if ticket.assigned_to_id != user.id:
                raise BusinessRuleError(
                    "Support agents can access notes only on tickets assigned to them."
                )

    def _assert_edit_access(
        self,
        user: User,
        note: TicketInternalNote,
        role: TenantMembershipRole,
    ) -> None:
        """Raise if user may not edit this specific note."""
        if role == TenantMembershipRole.CUSTOMER:
            raise BusinessRuleError("Customers cannot edit internal notes.")
        if role == TenantMembershipRole.SUPPORT_AGENT:
            if note.author_user_id != user.id:
                raise BusinessRuleError(
                    "Support agents can only edit their own notes."
                )

    # ------------------------------------------------------------------
    # CRUD operations
    # ------------------------------------------------------------------

    async def list_notes(
        self,
        ticket_id: uuid.UUID,
        *,
        actor: User,
        actor_role: TenantMembershipRole,
    ) -> list[TicketInternalNote]:
        ticket = await self._get_ticket(ticket_id)
        self._assert_note_access(actor, ticket, actor_role)
        result = await self.session.execute(
            select(TicketInternalNote)
            .where(TicketInternalNote.ticket_id == ticket_id)
            .order_by(TicketInternalNote.created_at)
            .options(selectinload(TicketInternalNote.author))
        )
        return list(result.scalars().all())

    async def create_note(
        self,
        ticket_id: uuid.UUID,
        body: str,
        *,
        actor: User,
        actor_role: TenantMembershipRole,
    ) -> dict[str, Any]:
        ticket = await self._get_ticket(ticket_id)
        self._assert_note_access(actor, ticket, actor_role)

        note = TicketInternalNote(
            ticket_id=ticket_id,
            author_user_id=actor.id,
            body=body,
        )
        self.session.add(note)
        await self.session.commit()
        await self.session.refresh(note)
        note.author = actor
        await self._mark_summary_stale(ticket_id, reason="internal_note_created")
        return self.note_to_read(note)

    async def update_note(
        self,
        note_id: uuid.UUID,
        ticket_id: uuid.UUID,
        body: str,
        *,
        actor: User,
        actor_role: TenantMembershipRole,
    ) -> dict[str, Any]:
        note = await self.session.get(
            TicketInternalNote,
            note_id,
            options=[selectinload(TicketInternalNote.author)],
        )
        if note is None or note.ticket_id != ticket_id:
            raise ResourceNotFoundError("Internal note not found.")
        self._assert_edit_access(actor, note, actor_role)

        note.body = body
        note.is_edited = True
        note.edited_at = datetime.now(timezone.utc)
        await self._mark_summary_stale(ticket_id, reason="internal_note_updated")
        await self.session.commit()
        await self.session.refresh(note)
        await self.session.refresh(note, ["author"])
        return self.note_to_read(note)

    # ------------------------------------------------------------------
    # Memory staleness helper
    # ------------------------------------------------------------------

    async def _mark_summary_stale(
        self,
        ticket_id: uuid.UUID,
        reason: str,
    ) -> None:
        await ConversationMemoryService(self.session).mark_summary_stale(
            ticket_id=ticket_id,
            reason=reason,
        )

    # ------------------------------------------------------------------
    # Schema conversion helper (used by API and workspace layers)
    # ------------------------------------------------------------------

    @staticmethod
    def note_to_read(note: TicketInternalNote) -> dict:
        """Return a dict suitable for TicketInternalNoteRead.model_validate."""
        author = note.author
        return {
            "id": note.id,
            "ticket_id": note.ticket_id,
            "author_id": note.author_user_id,
            "author_name": author.full_name if author else "Unknown",
            "author_role": author.role.value if author else "unknown",
            "body": note.body,
            "is_edited": note.is_edited,
            "edited_at": note.edited_at,
            "created_at": note.created_at,
            "updated_at": note.updated_at,
        }
