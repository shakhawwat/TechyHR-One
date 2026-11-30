from app.api.v1.evaluations import router


def test_evaluation_routes_are_registered() -> None:
    paths = {route.path for route in router.routes if hasattr(route, "path")}

    assert "/evaluations/agent-runs/{agent_run_id}" in paths
    assert "/evaluations/agent-runs/{agent_run_id}/current" in paths
    assert "/evaluations/agent-runs/{agent_run_id}/history" in paths
    assert "/evaluations/datasets" in paths
    assert "/evaluations/datasets/{dataset_id}/execute" in paths
    assert "/evaluations/datasets/{dataset_id}/executions" in paths
