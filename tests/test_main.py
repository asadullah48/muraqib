from muraqib.main import build_app


def test_runnable_app_contains_only_governed_write_route():
    app = build_app()
    paths = {route.path for route in app.routes}
    assert {"/health", "/v1/cases/{case_id}/commit", "/v1/ap/status/{invoice_id}"} <= paths
    assert "/v1/actions/commit" not in paths
    assert all("execute" not in path and "pay" not in path for path in paths)

