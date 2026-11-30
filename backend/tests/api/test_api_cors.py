def _preflight(client, origin: str):
    return client.options(
        "/api/repos",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )


def test_configured_frontend_origin_is_allowed(client):
    response = _preflight(client, "http://localhost:3000")
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert response.headers.get("access-control-allow-credentials") != "true"


def test_other_origins_are_not_allowed(client):
    response = _preflight(client, "https://evil.example")
    assert "access-control-allow-origin" not in response.headers
