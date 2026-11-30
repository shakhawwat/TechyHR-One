from uuid import UUID


def test_admin_can_list_agent_runs(client):
    response = client.get("/agent-runs")

    assert response.status_code == 200
    payload = response.json()
    assert set(payload) == {
        "items",
        "page",
        "page_size",
        "total",
        "total_pages",
    }
    assert payload["page"] == 1
    assert payload["page_size"] == 25
    assert isinstance(payload["items"], list)


def test_agent_run_list_uses_run_uuid_for_detail_and_trace(client):
    response = client.get("/agent-runs")

    assert response.status_code == 200
    items = response.json()["items"]
    if not items:
        return

    item = items[0]
    assert UUID(item["id"])
    assert UUID(item["ticket_id"])
    assert item["id"] != item["ticket_number"]
    assert item["ticket_number"].startswith("T")

    detail_response = client.get(f"/ai/runs/{item['id']}")
    trace_response = client.get(f"/traces/agent-runs/{item['id']}")

    assert detail_response.status_code == 200
    assert trace_response.status_code == 200


def test_agent_run_list_caps_page_size(client):
    response = client.get("/agent-runs", params={"page_size": 101})

    assert response.status_code == 422


def test_agent_run_list_response_omits_sensitive_content(client):
    response = client.get("/agent-runs")

    assert response.status_code == 200
    for item in response.json()["items"]:
        assert "draft_response" not in item
        assert "state_json" not in item
        assert "error_message" not in item
