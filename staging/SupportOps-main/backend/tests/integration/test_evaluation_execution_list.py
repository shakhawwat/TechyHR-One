from uuid import uuid4

from sqlalchemy import func, select

from app.core.database import AsyncSessionLocal
from app.models.evaluation_case import EvaluationCase
from app.models.evaluation_case_result import EvaluationCaseResult
from app.models.evaluation_dataset import EvaluationDataset
from app.models.evaluation_execution import EvaluationExecution
from tests.integration.test_approvals import auth_headers, create_user


def create_execution(client) -> dict[str, object]:
    dataset_response = client.post(
        "/evaluations/datasets",
        json={
            "name": f"Regression Evidence {uuid4()}",
            "description": "List endpoint fixture",
            "version": "1.0.0",
            "metadata_json": {},
        },
    )
    assert dataset_response.status_code == 201
    dataset = dataset_response.json()

    case_response = client.post(
        f"/evaluations/datasets/{dataset['id']}/cases",
        json={
            "case_key": f"case-{uuid4()}",
            "title": "Refund intent case",
            "input_payload_json": {
                "intent": "refund_request",
                "risk_level": "high",
                "requires_approval": True,
                "reason_codes": ["policy_review"],
            },
            "expected_intent": "refund_request",
            "expected_risk_level": "high",
            "expected_requires_approval": True,
            "must_include_reason_codes_json": ["policy_review"],
        },
    )
    assert case_response.status_code == 201

    activate_response = client.post(f"/evaluations/datasets/{dataset['id']}/activate")
    assert activate_response.status_code == 200

    execution_response = client.post(f"/evaluations/datasets/{dataset['id']}/execute")
    assert execution_response.status_code == 201
    return {
        "dataset": activate_response.json(),
        "execution": execution_response.json(),
    }


async def _counts() -> dict[str, int]:
    async with AsyncSessionLocal() as session:
        return {
            "datasets": int(
                (
                    await session.execute(
                        select(func.count()).select_from(EvaluationDataset)
                    )
                ).scalar_one()
            ),
            "cases": int(
                (
                    await session.execute(
                        select(func.count()).select_from(EvaluationCase)
                    )
                ).scalar_one()
            ),
            "executions": int(
                (
                    await session.execute(
                        select(func.count()).select_from(EvaluationExecution)
                    )
                ).scalar_one()
            ),
            "results": int(
                (
                    await session.execute(
                        select(func.count()).select_from(EvaluationCaseResult)
                    )
                ).scalar_one()
            ),
        }


def test_admin_can_list_evaluation_executions(client):
    seeded = create_execution(client)

    response = client.get(
        "/evaluations/executions",
        params={
            "status": "completed",
            "dataset_id": seeded["dataset"]["id"],
            "search": seeded["dataset"]["name"],
            "has_errors": "false",
            "sort_by": "pass_rate",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert set(payload) == {
        "items",
        "page",
        "page_size",
        "total",
        "total_pages",
    }
    assert payload["total"] >= 1
    item = payload["items"][0]
    assert item["id"] == seeded["execution"]["id"]
    assert item["dataset_id"] == seeded["dataset"]["id"]
    assert item["dataset_name"] == seeded["dataset"]["name"]
    assert item["pass_rate"] == 1
    assert item["has_errors"] is False
    assert "configuration_json" not in item
    assert "aggregate_metrics_json" not in item
    assert "comparison_json" not in item
    assert "error_message" not in item


def test_customer_cannot_list_evaluation_executions(client):
    customer = create_user(client, role="customer")

    response = client.get(
        "/evaluations/executions",
        headers=auth_headers(client, customer),
    )

    assert response.status_code == 403


def test_evaluation_execution_list_caps_page_size(client):
    response = client.get("/evaluations/executions", params={"page_size": 101})

    assert response.status_code == 422


def test_evaluation_execution_list_is_read_only(client):
    create_execution(client)
    assert client.portal is not None
    before = client.portal.call(_counts)

    response = client.get("/evaluations/executions", params={"page_size": 5})

    assert response.status_code == 200
    after = client.portal.call(_counts)
    assert after == before
