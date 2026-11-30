from app.api.v1.analytics import router


def test_analytics_routes_are_registered() -> None:
    paths = {route.path for route in router.routes if hasattr(route, "path")}

    assert "/analytics/overview" in paths
    assert "/analytics/agent-runs" in paths
    assert "/analytics/approvals" in paths
    assert "/analytics/memory" in paths
