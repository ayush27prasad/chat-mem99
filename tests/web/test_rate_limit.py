from fastapi.testclient import TestClient

from tests.fakes import FakeLLM
from tests.web.conftest import WebClientFactory
from web.rate_limit import SlidingWindow


def post_chat(client: TestClient, *, user: str = "user-1", ip: str | None = None):
    headers = {"x-real-ip": ip} if ip else {}
    return client.post(
        "/chat",
        json={"user_id": user, "session_id": "session-1", "message": "Hello"},
        headers=headers,
    )


def test_chat_passes_through_under_the_limits(web_client: TestClient, llm: FakeLLM) -> None:
    response = post_chat(web_client)

    assert response.status_code == 200
    assert response.json()["response"] == "fake reply"


def test_user_limit_blocks_only_that_user(make_web_client: WebClientFactory) -> None:
    client = make_web_client(user_requests_per_minute=2)
    post_chat(client, user="user-1")
    post_chat(client, user="user-1")

    blocked = post_chat(client, user="user-1")
    other_user = post_chat(client, user="user-2")

    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) >= 1
    assert other_user.status_code == 200


def test_ip_limit_counts_each_address_separately(make_web_client: WebClientFactory) -> None:
    client = make_web_client(ip_requests_per_minute=2)
    post_chat(client, user="user-1", ip="203.0.113.1")
    post_chat(client, user="user-2", ip="203.0.113.1")

    same_address = post_chat(client, user="user-3", ip="203.0.113.1")
    other_address = post_chat(client, user="user-4", ip="203.0.113.2")

    assert same_address.status_code == 429
    assert other_address.status_code == 200


def test_daily_cap_blocks_everyone(make_web_client: WebClientFactory) -> None:
    client = make_web_client(daily_request_cap=2)
    post_chat(client, user="user-1", ip="203.0.113.1")
    post_chat(client, user="user-2", ip="203.0.113.2")

    blocked = post_chat(client, user="user-3", ip="203.0.113.3")

    assert blocked.status_code == 429
    assert "daily" in blocked.json()["detail"]


def test_blocked_request_never_reaches_the_llm(
    make_web_client: WebClientFactory, llm: FakeLLM
) -> None:
    client = make_web_client(user_requests_per_minute=1)
    post_chat(client)

    post_chat(client)

    assert len(llm.generate_calls) == 1


def test_invalid_body_is_rejected_without_using_the_allowance(
    make_web_client: WebClientFactory,
) -> None:
    client = make_web_client(ip_requests_per_minute=1)

    invalid = client.post("/chat", json={"session_id": "session-1", "message": "Hello"})
    valid = post_chat(client)

    assert invalid.status_code == 422
    assert valid.status_code == 200


def test_only_chat_is_limited(make_web_client: WebClientFactory) -> None:
    client = make_web_client(ip_requests_per_minute=1)
    post_chat(client)

    assert client.get("/users/user-1/memories").status_code == 200


def test_window_frees_up_as_time_passes() -> None:
    now = 0.0
    window = SlidingWindow(limit=2, window=60.0, clock=lambda: now)
    window.record("key")
    now = 30.0
    window.record("key")

    assert window.wait_time("key") == 30.0
    now = 60.0
    assert window.wait_time("key") == 0.0
