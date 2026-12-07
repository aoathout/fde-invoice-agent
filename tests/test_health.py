"""The skeleton serves a health check and a status page."""

from fastapi.testclient import TestClient

from invoice_agent.config import Settings
from invoice_agent.constants import HEALTH_PATH, REQUEST_ID_HEADER, SERVICE_NAME, SERVICE_TITLE
from invoice_agent.main import create_app


def test_health_is_ok() -> None:
    settings = Settings(_env_file=None, app_env="test")
    with TestClient(create_app(settings)) as client:
        response = client.get(HEALTH_PATH, headers={REQUEST_ID_HEADER: "test-id"})

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": SERVICE_NAME,
        "version": response.json()["version"],
        "environment": "test",
        "llm_provider": "fixture",
    }
    assert response.headers[REQUEST_ID_HEADER] == "test-id"


def test_home_page_names_the_engagement() -> None:
    settings = Settings(_env_file=None)
    with TestClient(create_app(settings)) as client:
        response = client.get("/")

    assert response.status_code == 200
    assert SERVICE_TITLE in response.text
    assert "review queue" in response.text
    assert HEALTH_PATH in response.text
