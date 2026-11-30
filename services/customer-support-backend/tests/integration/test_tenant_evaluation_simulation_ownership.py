import os
from uuid import uuid4
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core.database import AsyncSessionLocal
from app.models.evaluation_dataset import EvaluationDataset
from app.models.evaluation_execution import EvaluationExecution
from app.models.simulation_run import SimulationRun
from app.models.tenant import TenantMembershipRole
from app.models.user import UserRole
from app.schemas.user import UserCreate
from app.services.tenant import TenantService
from app.services.tenant_membership import TenantMembershipService
from app.services.user import UserService


PASSWORD = "StrongPassword123!"


async def _create_user_direct(*, role: UserRole, name: str = "Tenant Eval User"):
    async with AsyncSessionLocal() as session:
        return await UserService(session).create_user(
            UserCreate(
                email=f"tenant-eval-sim-{role.value}-{uuid4()}@example.com",
                password=PASSWORD,
                full_name=name,
                role=role,
            )
        )


async def _create_tenant_direct(*, label: str):
    async with AsyncSessionLocal() as session:
        return await TenantService(session).create_tenant(
            name=f"Evaluation Simulation Tenant {label}",
            slug=f"eval-sim-tenant-{label.lower()}-{uuid4()}",
        )


async def _create_membership_direct(*, tenant_id, user_id, role):
    async with AsyncSessionLocal() as session:
        return await TenantMembershipService(session).create_membership(
            tenant_id=tenant_id,
            user_id=user_id,
            role=role,
        )


async def _get_dataset_tenant_id(dataset_id):
    async with AsyncSessionLocal() as session:
        dataset = await session.get(EvaluationDataset, dataset_id)
        assert dataset is not None
        return dataset.tenant_id


async def _get_execution_tenant_id(execution_id):
    async with AsyncSessionLocal() as session:
        execution = await session.get(EvaluationExecution, execution_id)
        assert execution is not None
        return execution.tenant_id


async def _get_simulation_tenant_id(simulation_id):
    async with AsyncSessionLocal() as session:
        simulation = await session.get(SimulationRun, simulation_id)
        assert simulation is not None
        return simulation.tenant_id


def _login(client: TestClient, *, email: str) -> str:
    response = client.post(
        "/auth/login",
        data={"username": email, "password": PASSWORD},
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def _headers(token: str, tenant_id) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "X-Tenant-ID": str(tenant_id),
    }


def _setup_admin_for_two_tenants(client: TestClient):
    administrator = client.portal.call(
        _create_user_direct,
        role=UserRole.ADMINISTRATOR,
        name="Tenant Evaluation Simulation Administrator",
    )
    tenant_a = client.portal.call(_create_tenant_direct, label="A")
    tenant_b = client.portal.call(_create_tenant_direct, label="B")
    for tenant in (tenant_a, tenant_b):
        client.portal.call(
            _create_membership_direct,
            tenant_id=tenant.id,
            user_id=administrator.id,
            role=TenantMembershipRole.ADMINISTRATOR,
        )
    return tenant_a, tenant_b, _login(client, email=administrator.email)


def _create_dataset(client: TestClient, *, token: str, tenant, name: str):
    response = client.post(
        "/evaluations/datasets",
        headers=_headers(token, tenant.id),
        json={
            "name": name,
            "description": "Tenant-owned evaluation dataset",
            "version": "1.0.0",
            "metadata_json": {"marker": name},
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _add_case(client: TestClient, *, token: str, tenant, dataset_id: str):
    response = client.post(
        f"/evaluations/datasets/{dataset_id}/cases",
        headers=_headers(token, tenant.id),
        json={
            "case_key": f"case-{uuid4()}",
            "title": "Tenant evaluation case",
            "input_payload_json": {
                "intent": "refund_request",
                "queue": "tenant-private-queue",
                "policy_result": {"tenant_sensitive": True},
            },
            "expected_intent": "refund_request",
            "expected_queue": "tenant-private-queue",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_evaluation_dataset_execution_and_results_are_tenant_owned(
    client: TestClient,
) -> None:
    tenant_a, tenant_b, token = _setup_admin_for_two_tenants(client)
    dataset_a = _create_dataset(
        client,
        token=token,
        tenant=tenant_a,
        name=f"Tenant A Evaluation {uuid4()}",
    )
    dataset_b = _create_dataset(
        client,
        token=token,
        tenant=tenant_b,
        name=f"Tenant B Evaluation {uuid4()}",
    )
    _add_case(client, token=token, tenant=tenant_b, dataset_id=dataset_b["id"])

    assert client.portal.call(_get_dataset_tenant_id, dataset_a["id"]) == tenant_a.id
    assert client.portal.call(_get_dataset_tenant_id, dataset_b["id"]) == tenant_b.id

    list_a = client.get(
        "/evaluations/datasets",
        headers=_headers(token, tenant_a.id),
    )
    assert list_a.status_code == 200
    dataset_ids = [item["id"] for item in list_a.json()]
    assert dataset_a["id"] in dataset_ids
    assert dataset_b["id"] not in dataset_ids

    assert client.get(
        f"/evaluations/datasets/{dataset_b['id']}",
        headers=_headers(token, tenant_a.id),
    ).status_code == 404
    assert client.post(
        f"/evaluations/datasets/{dataset_b['id']}/cases",
        headers=_headers(token, tenant_a.id),
        json={
            "case_key": f"cross-{uuid4()}",
            "title": "Cross tenant case",
        },
    ).status_code == 404
    assert client.post(
        f"/evaluations/datasets/{dataset_b['id']}/activate",
        headers=_headers(token, tenant_a.id),
    ).status_code == 404

    execution_b = client.post(
        f"/evaluations/datasets/{dataset_b['id']}/execute",
        headers=_headers(token, tenant_b.id),
    )
    assert execution_b.status_code == 201, execution_b.text
    execution_b_payload = execution_b.json()
    assert (
        client.portal.call(_get_execution_tenant_id, execution_b_payload["id"])
        == tenant_b.id
    )

    list_executions_a = client.get(
        "/evaluations/executions",
        headers=_headers(token, tenant_a.id),
    )
    assert list_executions_a.status_code == 200
    execution_ids = [item["id"] for item in list_executions_a.json()["items"]]
    assert execution_b_payload["id"] not in execution_ids

    assert client.get(
        f"/evaluations/executions/{execution_b_payload['id']}",
        headers=_headers(token, tenant_a.id),
    ).status_code == 404
    assert client.get(
        f"/evaluations/executions/{execution_b_payload['id']}/results",
        headers=_headers(token, tenant_a.id),
    ).status_code == 404
    assert client.get(
        f"/evaluations/executions/{execution_b_payload['id']}/results",
        headers=_headers(token, tenant_b.id),
    ).status_code == 200


def test_simulation_runs_scenarios_and_reports_are_tenant_owned(
    client: TestClient,
) -> None:
    tenant_a, tenant_b, token = _setup_admin_for_two_tenants(client)
    with patch.dict(os.environ, {"SIMULATION_MODE": "true"}):
        simulation_a = client.post(
            "/simulations",
            headers=_headers(token, tenant_a.id),
            json={"name": "Tenant A Simulation", "seed": 2026},
        )
        assert simulation_a.status_code == 201, simulation_a.text
        simulation_b = client.post(
            "/simulations",
            headers=_headers(token, tenant_b.id),
            json={"name": "Tenant B Simulation", "seed": 2027},
        )
        assert simulation_b.status_code == 201, simulation_b.text

        simulation_a_payload = simulation_a.json()
        simulation_b_payload = simulation_b.json()
        assert (
            client.portal.call(_get_simulation_tenant_id, simulation_a_payload["id"])
            == tenant_a.id
        )
        assert (
            client.portal.call(_get_simulation_tenant_id, simulation_b_payload["id"])
            == tenant_b.id
        )

        list_a = client.get(
            "/simulations",
            headers=_headers(token, tenant_a.id),
        )
        assert list_a.status_code == 200
        simulation_ids = [item["id"] for item in list_a.json()]
        assert simulation_a_payload["id"] in simulation_ids
        assert simulation_b_payload["id"] not in simulation_ids

        assert client.get(
            f"/simulations/{simulation_b_payload['id']}",
            headers=_headers(token, tenant_a.id),
        ).status_code == 404
        assert client.post(
            f"/simulations/{simulation_b_payload['id']}/cancel",
            headers=_headers(token, tenant_a.id),
        ).status_code == 404
        assert client.get(
            f"/simulations/{simulation_b_payload['id']}/scenarios",
            headers=_headers(token, tenant_a.id),
        ).status_code == 404
        assert client.get(
            f"/simulations/{simulation_b_payload['id']}/report",
            headers=_headers(token, tenant_a.id),
        ).status_code == 404
