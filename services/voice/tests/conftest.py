from uuid import UUID

import pytest

from voice_service.domain import ActorContext, ActorKind
from voice_service.mocks import MockCallingTransport, MockHumanHandover
from voice_service.service import CallService, InMemoryCallEventSink, InMemoryCallRepository


TENANT_A = UUID("10000000-0000-0000-0000-000000000001")
TENANT_B = UUID("20000000-0000-0000-0000-000000000002")


@pytest.fixture
def actor_a() -> ActorContext:
    return ActorContext(TENANT_A, "actor-a", ActorKind.EMPLOYEE, True)


@pytest.fixture
def actor_b() -> ActorContext:
    return ActorContext(TENANT_B, "actor-b", ActorKind.HUMAN_AGENT, True)


@pytest.fixture
def transport() -> MockCallingTransport:
    return MockCallingTransport()


@pytest.fixture
def handover() -> MockHumanHandover:
    return MockHumanHandover()


@pytest.fixture
def events() -> InMemoryCallEventSink:
    return InMemoryCallEventSink()


@pytest.fixture
def service(
    transport: MockCallingTransport,
    handover: MockHumanHandover,
    events: InMemoryCallEventSink,
) -> CallService:
    return CallService(
        repository=InMemoryCallRepository(),
        events=events,
        transport=transport,
        handover=handover,
    )
