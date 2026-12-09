from fastapi.testclient import TestClient

from tests.fakes import FakeLLM
from tests.web.conftest import WebClientFactory

CODE = {"x-access-code": "12345"}
CHAT = {"user_id": "user-1", "session_id": "session-1", "message": "Hello"}


def test_everything_is_open_when_no_code_is_set(web_client: TestClient) -> None:
    assert web_client.get("/access").status_code == 204
    assert web_client.post("/chat", json=CHAT).status_code == 200


def test_page_and_health_check_stay_open(make_web_client: WebClientFactory) -> None:
    client = make_web_client(access_code="12345")

    assert client.get("/").status_code == 200
    assert client.get("/health").status_code == 200


def test_requests_without_the_code_are_refused(
    make_web_client: WebClientFactory, llm: FakeLLM
) -> None:
    client = make_web_client(access_code="12345")

    assert client.get("/access").status_code == 401
    assert client.post("/chat", json=CHAT).status_code == 401
    assert client.get("/users/user-1/memories").status_code == 401
    assert client.delete("/users/user-1").status_code == 401
    assert llm.generate_calls == []


def test_requests_with_the_code_pass(make_web_client: WebClientFactory) -> None:
    client = make_web_client(access_code="12345")

    assert client.get("/access", headers=CODE).status_code == 204
    assert client.post("/chat", json=CHAT, headers=CODE).status_code == 200


def test_repeated_wrong_codes_are_blocked_for_a_while(make_web_client: WebClientFactory) -> None:
    client = make_web_client(access_code="12345", access_attempts_per_minute=2)
    wrong = {"x-access-code": "00000"}
    client.get("/access", headers=wrong)
    client.get("/access", headers=wrong)

    blocked = client.get("/access", headers=CODE)
    other_address = client.get("/access", headers={**CODE, "x-real-ip": "203.0.113.9"})

    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) >= 1
    assert other_address.status_code == 204


def test_a_four_digit_code_is_accepted(make_web_client: WebClientFactory) -> None:
    client = make_web_client(access_code="2468")

    assert client.get("/access", headers={"x-access-code": "2468"}).status_code == 204
    assert client.get("/access", headers={"x-access-code": "24680"}).status_code == 401


def test_a_missing_code_does_not_count_as_a_wrong_one(make_web_client: WebClientFactory) -> None:
    client = make_web_client(access_code="12345", access_attempts_per_minute=1)
    client.get("/access")
    client.get("/access")

    assert client.get("/access", headers=CODE).status_code == 204
