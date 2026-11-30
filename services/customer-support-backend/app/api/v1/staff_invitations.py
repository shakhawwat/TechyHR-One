import uuid
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, status

from app.core.dependencies import DatabaseSession
from app.core.exceptions import BusinessRuleError, ResourceNotFoundError
from app.core.tenant_context import TenantSupervisorContext
from app.models.tenant import TenantMembershipRole
from app.schemas.staff_invitation import (
    StaffInvitationCreate,
    StaffInvitationCreateResponse,
    StaffInvitationExchange,
    StaffInvitationExchangeResponse,
    StaffInvitationPreview,
    StaffInvitationPreviewResponse,
    StaffInvitationResend,
    StaffInvitationResendResponse,
    StaffInvitationRead,
)
from app.services.firebase_identity import FirebaseIdentityError, firebase_token_verifier
from app.services.staff_invitation import StaffInvitationService


router = APIRouter(
    prefix="/staff/invitations",
    tags=["staff-invitations"],
)


@router.post("", response_model=StaffInvitationCreateResponse, status_code=status.HTTP_201_CREATED)
async def create_staff_invitation(
    payload: StaffInvitationCreate,
    auth_context: TenantSupervisorContext,
    session: DatabaseSession,
) -> StaffInvitationCreateResponse:
    invitation, token, invitation_url = await StaffInvitationService(session).create_invitation(
        tenant_id=auth_context.tenant.id,
        tenant_status=auth_context.tenant.status,
        actor_user_id=auth_context.user.id,
        actor_role=auth_context.role,
        payload=payload,
    )
    return StaffInvitationCreateResponse(
        invitation=StaffInvitationRead.model_validate(invitation),
        invitation_token=token,
        invitation_url=invitation_url,
        delivery_status=invitation.delivery_status,
        delivery_error=invitation.delivery_error,
    )


@router.get("", response_model=list[StaffInvitationRead])
async def list_staff_invitations(
    auth_context: TenantSupervisorContext,
    session: DatabaseSession,
) -> list[StaffInvitationRead]:
    invitations = await StaffInvitationService(session).list_invitations(
        tenant_id=auth_context.tenant.id,
    )
    return [StaffInvitationRead.model_validate(item) for item in invitations]


@router.post("/{invitation_id}/revoke", response_model=StaffInvitationRead)
async def revoke_staff_invitation(
    invitation_id: uuid.UUID,
    auth_context: TenantSupervisorContext,
    session: DatabaseSession,
) -> StaffInvitationRead:
    invitation = await StaffInvitationService(session).revoke_invitation(
        tenant_id=auth_context.tenant.id,
        actor_user_id=auth_context.user.id,
        actor_role=auth_context.role,
        invitation_id=invitation_id,
    )
    return StaffInvitationRead.model_validate(invitation)


@router.post("/{invitation_id}/resend", response_model=StaffInvitationResendResponse)
async def resend_staff_invitation(
    invitation_id: uuid.UUID,
    payload: StaffInvitationResend,
    auth_context: TenantSupervisorContext,
    session: DatabaseSession,
) -> StaffInvitationResendResponse:
    invitation, token, invitation_url = await StaffInvitationService(session).resend_invitation(
        tenant_id=auth_context.tenant.id,
        tenant_status=auth_context.tenant.status,
        actor_user_id=auth_context.user.id,
        actor_role=auth_context.role,
        invitation_id=invitation_id,
        expires_in_hours=payload.expires_in_hours,
    )
    return StaffInvitationResendResponse(
        invitation=StaffInvitationRead.model_validate(invitation),
        invitation_token=token,
        invitation_url=invitation_url,
        delivery_status=invitation.delivery_status,
        delivery_error=invitation.delivery_error,
    )


@router.post("/preview", response_model=StaffInvitationPreviewResponse)
async def preview_staff_invitation(
    payload: StaffInvitationPreview,
    session: DatabaseSession,
) -> StaffInvitationPreviewResponse:
    try:
        invitation = await StaffInvitationService(session).preview_invitation(
            invitation_token=payload.invitation_token,
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Staff invitation not found.",
        ) from exc
    except BusinessRuleError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    return StaffInvitationPreviewResponse(
        invited_email=invitation.invited_email,
        workspace_name=invitation.tenant.name,
        role=TenantMembershipRole(invitation.intended_role),
        expires_at=invitation.expires_at,
    )


@router.post("/exchange", response_model=StaffInvitationExchangeResponse)
async def exchange_staff_invitation(
    payload: StaffInvitationExchange,
    session: DatabaseSession,
    authorization: Annotated[str | None, Header()] = None,
) -> StaffInvitationExchangeResponse:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Firebase ID token is required.",
        )

    firebase_token = authorization.split(" ", 1)[1].strip()
    if not firebase_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Firebase ID token is required.",
        )

    try:
        verified_identity = firebase_token_verifier.verify(firebase_token)
    except FirebaseIdentityError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc

    user, membership, invitation = await StaffInvitationService(
        session
    ).exchange_invitation(
        invitation_token=payload.invitation_token,
        firebase_identity=verified_identity,
        full_name=payload.full_name,
    )

    return StaffInvitationExchangeResponse(
        user_id=user.id,
        tenant_id=membership.tenant_id,
        membership_id=membership.id,
        role=membership.role,
        invitation_id=invitation.id,
    )
