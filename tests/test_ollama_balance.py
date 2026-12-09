import httpx

from app.services.llm import (
    BalanceError,
    fetch_ollama_balance,
    parse_ollama_balance,
)


def test_parse_credit_plan_balance_marks_low_when_total_is_small():
    parsed = parse_ollama_balance(
        {
            "included": {
                "balance_usd": 5,
                "allowance_usd": 100,
                "period": {"from": "2026-01-01T00:00:00Z", "until": "2026-02-01T00:00:00Z"},
            },
            "purchased": {"balance_usd": 2},
        }
    )
    assert parsed["plan"] == "credits"
    assert parsed["total_balance_usd"] == 7
    assert parsed["low"] is True


def test_parse_credit_plan_balance_not_low_when_healthy():
    parsed = parse_ollama_balance(
        {
            "included": {
                "balance_usd": 72.5,
                "allowance_usd": 100,
                "period": {"from": "2026-01-01T00:00:00Z", "until": "2026-02-01T00:00:00Z"},
            },
            "purchased": {"balance_usd": 25},
        }
    )
    assert parsed["low"] is False
    assert parsed["total_balance_usd"] == 97.5


def test_parse_legacy_plan_balance_marks_low_on_weekly_quota():
    parsed = parse_ollama_balance(
        {
            "included": {
                "session": {"remaining_percent": 80, "resets_at": "2026-10-01T07:00:00Z"},
                "weekly": {"remaining_percent": 10, "resets_at": "2026-10-05T00:00:00Z"},
            },
            "purchased": {"balance_usd": 25},
        }
    )
    assert parsed["plan"] == "legacy"
    assert parsed["weekly_remaining_percent"] == 10
    assert parsed["low"] is True


def test_fetch_ollama_balance_uses_balance_endpoint():
    def respond(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/balance"
        assert request.headers["authorization"] == "Bearer secret"
        return httpx.Response(
            200,
            json={
                "included": {"balance_usd": 40, "allowance_usd": 60, "period": {}},
                "purchased": {"balance_usd": 10},
            },
        )

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        payload = fetch_ollama_balance(api_key="secret", host="https://ollama.com", client=client)
    assert payload["total_balance_usd"] == 50


def test_fetch_ollama_balance_maps_auth_failure():
    def respond(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "unauthorized"})

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        try:
            fetch_ollama_balance(api_key="bad", host="https://ollama.com", client=client)
        except BalanceError as exc:
            assert "rejected" in str(exc)
        else:
            raise AssertionError("expected BalanceError")