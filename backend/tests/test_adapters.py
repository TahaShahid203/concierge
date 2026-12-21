"""Provider adapters tested with a mock HTTP transport: request shape, tool-call parsing, error mapping."""

import json

import httpx
import pytest

from apps.agent.domain.enums import ErrorCode
from apps.agent.llm.anthropic import AnthropicClient, _to_anthropic
from apps.agent.llm.base import LLMError, LLMRequest, ToolSpec
from apps.agent.llm.openrouter import OpenRouterClient, _to_openai
from apps.conversations.channels import ChannelPermanentError, ChannelTransientError, TwilioChannel

SPEC = ToolSpec("get_listing", "Get facts", {"type": "object", "properties": {"listing": {"type": "string"}}})
REQUEST = LLMRequest(system="sys", messages=[{"role": "user", "content": "hi"}], tools=[SPEC], model="m")


def client(handler, cls=OpenRouterClient):
    return cls(api_key="k", client=httpx.Client(transport=httpx.MockTransport(handler)))


def test_openrouter_parses_tool_calls_and_usage():
    def handler(request):
        body = json.loads(request.content)
        assert (
            body["messages"][0] == {"role": "system", "content": "sys"}
            and body["tools"][0]["function"]["name"] == "get_listing"
        )
        assert request.headers["Authorization"] == "Bearer k"
        return httpx.Response(
            200,
            json={
                "model": "m",
                "usage": {"prompt_tokens": 11, "completion_tokens": 3},
                "choices": [
                    {
                        "message": {
                            "content": "",
                            "tool_calls": [
                                {"id": "c1", "function": {"name": "get_listing", "arguments": '{"listing": "L1"}'}}
                            ],
                        }
                    }
                ],
            },
        )

    result = client(handler).complete(REQUEST)
    assert result.tool_calls[0].name == "get_listing" and result.tool_calls[0].arguments == {"listing": "L1"}
    assert (result.input_tokens, result.output_tokens) == (11, 3)


@pytest.mark.parametrize(
    ("status", "headers", "code", "retry"),
    [
        (429, {"Retry-After": "7"}, ErrorCode.PROVIDER_RATE_LIMIT, 7.0),
        (503, {}, ErrorCode.PROVIDER_5XX, None),
    ],
)
def test_openrouter_maps_provider_errors(status, headers, code, retry):
    with pytest.raises(LLMError) as exc:
        client(lambda r: httpx.Response(status, headers=headers)).complete(REQUEST)
    assert exc.value.code == code and exc.value.retry_after == retry


def test_openrouter_maps_timeouts_and_garbage():
    def boom(request):
        raise httpx.ReadTimeout("slow")

    with pytest.raises(LLMError) as exc:
        client(boom).complete(REQUEST)
    assert exc.value.code == ErrorCode.PROVIDER_TIMEOUT
    with pytest.raises(LLMError) as exc:
        client(lambda r: httpx.Response(200, json={"nope": 1})).complete(REQUEST)
    assert exc.value.code == ErrorCode.INVALID_OUTPUT


def test_message_conversion_between_internal_and_provider_formats():
    internal = [
        {"role": "assistant", "content": "", "tool_calls": [{"id": "1", "name": "t", "arguments": {"a": 1}}]},
        {"role": "tool", "tool_call_id": "1", "content": "{}"},
    ]
    openai = _to_openai(internal)
    assert openai[0]["tool_calls"][0]["function"]["arguments"] == '{"a": 1}' and openai[1]["role"] == "tool"
    anthropic = _to_anthropic(internal)
    assert anthropic[0]["content"][0]["type"] == "tool_use" and anthropic[1]["content"][0]["type"] == "tool_result"


def test_anthropic_adapter_parses_tool_use_blocks():
    def handler(request):
        body = json.loads(request.content)
        assert body["system"] == "sys" and body["tools"][0]["input_schema"]["type"] == "object"
        return httpx.Response(
            200,
            json={
                "model": "m",
                "usage": {"input_tokens": 5, "output_tokens": 2},
                "content": [
                    {"type": "text", "text": "ok"},
                    {"type": "tool_use", "id": "t1", "name": "get_listing", "input": {"listing": "L2"}},
                ],
            },
        )

    result = client(handler, AnthropicClient).complete(REQUEST)
    assert result.text == "ok" and result.tool_calls[0].arguments == {"listing": "L2"}
    with pytest.raises(LLMError) as exc:
        client(lambda r: httpx.Response(429), AnthropicClient).complete(REQUEST)
    assert exc.value.code == ErrorCode.PROVIDER_RATE_LIMIT


def test_twilio_channel_success_and_error_classes(settings):
    settings.TWILIO_ACCOUNT_SID, settings.TWILIO_WHATSAPP_FROM = "AC1", "+15550001"

    def make(status, body=None):
        return TwilioChannel(
            httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(status, json=body or {})))
        )

    assert make(201, {"sid": "SM9"}).send_text("+14155550123", "hi") == "SM9"
    with pytest.raises(ChannelTransientError):
        make(503).send_text("+14155550123", "hi")
    with pytest.raises(ChannelTransientError):
        make(429).send_text("+14155550123", "hi")
    with pytest.raises(ChannelPermanentError) as exc:
        make(400, {"code": 63016, "message": "outside window"}).send_text("+14155550123", "hi")
    assert exc.value.code == "63016"
