import uuid
from datetime import datetime

from sqlalchemy import String, cast, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.conversation import Conversation
from app.models.message import Message, MessageSenderType, MessageVisibility
from app.models.message_attachment import MessageAttachment
from app.models.ticket_attachment import TicketAttachment


class MessageRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(
        self,
        message_id: uuid.UUID,
    ) -> Message | None:
        statement = (
            select(Message)
            .options(selectinload(Message.attachments))
            .where(Message.id == message_id)
        )
        result = await self.session.execute(statement)
        return result.scalars().first()

    async def list_by_conversation(
        self,
        conversation_id: uuid.UUID,
        *,
        visibility: MessageVisibility | None = None,
    ) -> list[Message]:
        statement = select(Message).options(
            selectinload(Message.attachments),
            selectinload(Message.sender)
        ).where(
            Message.conversation_id == conversation_id
        )
        if visibility is not None:
            statement = statement.where(
                Message.visibility == visibility
            )
        statement = statement.order_by(Message.created_at.asc())

        result = await self.session.execute(statement)
        return list(result.scalars().all())

    async def get_by_metadata_value(
        self,
        *,
        key: str,
        value: str,
    ) -> Message | None:
        statement = (
            select(Message)
            .options(selectinload(Message.attachments))
            .where(
                cast(
                    Message.message_metadata[key].astext,
                    String,
                )
                == value
            )
            .order_by(Message.created_at.desc())
        )

        result = await self.session.execute(statement)
        return result.scalars().first()

    async def create(
        self,
        *,
        conversation: Conversation,
        sender_id: uuid.UUID | None,
        sender_type: MessageSenderType,
        visibility: MessageVisibility,
        content: str,
        redacted_content: str | None,
        model_generated: bool,
        message_metadata: dict[str, object],
        created_at: datetime,
        attachments: list[dict] = None,
    ) -> Message:
        if attachments is None:
            attachments = []
        message = Message(
            conversation_id=conversation.id,
            sender_id=sender_id,
            sender_type=sender_type,
            visibility=visibility,
            content=content,
            redacted_content=redacted_content,
            model_generated=model_generated,
            message_metadata=message_metadata,
        )

        conversation.last_message_at = created_at

        self.session.add(message)
        await self.session.flush()

        for attachment_data in attachments:
            attachment = MessageAttachment(
                message_id=message.id,
                uploader_user_id=sender_id,
                storage_key=attachment_data["storage_key"],
                file_name=attachment_data["file_name"],
                content_type=attachment_data["content_type"],
                file_size_bytes=attachment_data["file_size_bytes"],
            )
            self.session.add(attachment)
            await self.session.flush()
            await self.session.execute(
                pg_insert(TicketAttachment)
                .values(
                    ticket_id=conversation.ticket_id,
                    message_id=message.id,
                    source_message_attachment_id=attachment.id,
                    uploaded_by_user_id=sender_id,
                    storage_key=attachment.storage_key,
                    file_name=attachment.file_name,
                    content_type=attachment.content_type,
                    file_size_bytes=attachment.file_size_bytes,
                    visibility=visibility.value,
                )
                .on_conflict_do_nothing(
                    constraint=(
                        "uq_ticket_attachments_ticket_source_message_attachment"
                    )
                )
            )
            
        if attachments:
            await self.session.flush()

        return message
