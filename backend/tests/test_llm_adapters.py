def test_anthropic_conversion_answers_every_tool_use():
    """Anthropic returns 400 if any tool_use lacks a tool_result in the next user message."""
    from apps.agent.llm.anthropic import _to_anthropic

    calls = [{"id": "a", "name": "x", "arguments": {}}, {"id": "b", "name": "final_answer", "arguments": {}}]
    out = _to_anthropic(
        [
            {"role": "user", "content": "hi"},
            {"role": "assistant", "content": "", "tool_calls": calls},
            {"role": "tool", "tool_call_id": "a", "content": "{}"},
            {"role": "user", "content": "Your answer was rejected."},
        ]
    )
    results = [b for b in out[2]["content"] if b["type"] == "tool_result"]
    assert {b["tool_use_id"] for b in results} == {"a", "b"} and out[2]["content"][-1]["type"] == "text"
    ends_with_calls = _to_anthropic([{"role": "assistant", "content": "", "tool_calls": calls}])
    assert [b["tool_use_id"] for b in ends_with_calls[1]["content"]] == ["a", "b"]
