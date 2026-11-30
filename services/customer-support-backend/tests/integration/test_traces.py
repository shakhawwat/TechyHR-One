from app.api.v1.traces import router


def test_trace_routes_are_registered() -> None:
    paths = {route.path for route in router.routes if hasattr(route, "path")}

    assert "/traces/agent-runs/{agent_run_id}" in paths
    assert "/traces/agent-runs/{agent_run_id}/steps/{step_id}" in paths
    assert "/traces/tickets/{ticket_id}" in paths
