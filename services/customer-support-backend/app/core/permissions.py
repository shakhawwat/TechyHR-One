from app.models.user import UserRole


ROLE_PERMISSIONS: dict[UserRole, set[str]] = {
    UserRole.CUSTOMER: {
        "customer:read_self",
        "order:read_self",
        "ticket:create_self",
        "ticket:read_self",
        "message:create_self",
        "message:read_self",
    },
    UserRole.SUPPORT_AGENT: {
        "customer:read",
        "order:read",
        "ticket:read",
        "ticket:update",
        "conversation:read",
        "conversation:update",
        "message:create",
        "message:read",
    },
    UserRole.SUPERVISOR: {
        "customer:read",
        "order:read",
        "ticket:create",
        "ticket:read",
        "ticket:update",
        "ticket:assign",
        "conversation:create",
        "conversation:read",
        "conversation:update",
        "message:create",
        "message:read",
        "approval:review",
    },
    UserRole.ADMINISTRATOR: {
        "user:create",
        "user:read",
        "user:update",
        "customer:create",
        "customer:read",
        "customer:update",
        "order:create",
        "order:read",
        "order:update",
        "ticket:create",
        "ticket:read",
        "ticket:update",
        "ticket:assign",
        "conversation:create",
        "conversation:read",
        "conversation:update",
        "message:create",
        "message:read",
        "approval:review",
        "system:admin",
    },
}


def get_role_permissions(
    role: UserRole,
) -> list[str]:
    return sorted(ROLE_PERMISSIONS.get(role, set()))
