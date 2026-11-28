import json

import httpx
import pytest

from citizienshares.sandbox import LINKS_ENDPOINT, create_test_link

TEST_LINK = "https://payment-links.mollie.com/payment/example"


def test_sends_one_single_use_euro_donation() -> None:
    def mollie(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert str(request.url) == LINKS_ENDPOINT
        assert request.headers["Authorization"] == "Bearer test_example"
        assert json.loads(request.content) == {
            "description": "Village hall roof repair (test donation)",
            "amount": {"currency": "EUR", "value": "5.00"},
            "reusable": False,
        }
        return httpx.Response(
            201, json={"mode": "test", "_links": {"paymentLink": {"href": TEST_LINK}}}
        )

    with httpx.Client(transport=httpx.MockTransport(mollie)) as client:
        assert create_test_link(client, "test_example") == TEST_LINK


@pytest.mark.parametrize("key", ["", "test_", "live_example", "access_example"])
def test_rejects_wrong_key_before_contacting_mollie(key: str) -> None:
    def unexpected_request(request: httpx.Request) -> httpx.Response:
        pytest.fail("Unexpected network request")

    with (
        httpx.Client(transport=httpx.MockTransport(unexpected_request)) as client,
        pytest.raises(ValueError, match="test API key"),
    ):
        create_test_link(client, key)


@pytest.mark.parametrize(
    "result",
    [
        {"mode": "live", "_links": {"paymentLink": {"href": TEST_LINK}}},
        {"mode": "test", "_links": {}},
        {"mode": "test", "_links": {"paymentLink": {"href": "https://example.org/pay"}}},
    ],
)
def test_rejects_unexpected_response(result: dict[str, object]) -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(201, json=result))
    with (
        httpx.Client(transport=transport) as client,
        pytest.raises(ValueError, match="test checkout link"),
    ):
        create_test_link(client, "test_example")
