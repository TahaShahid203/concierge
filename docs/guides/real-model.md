# Use a real model

By default a rule-based stand-in plays the model, which is enough to run the whole stack. To use a real model, set a provider in `.env`.

=== "Anthropic"

    ```ini
    LLM_PROVIDER=ANTHROPIC
    ANTHROPIC_API_KEY=your-key
    AGENT_MODEL=claude-haiku-5-5
    CLASSIFIER_MODEL=claude-haiku-5-5
    SUMMARY_MODEL=claude-haiku-5-5
    FALLBACK_MODEL=
    ```

=== "OpenRouter"

    ```ini
    LLM_PROVIDER=OPENROUTER
    OPENROUTER_API_KEY=your-key
    AGENT_MODEL=z-ai/glm-5.3:free
    CLASSIFIER_MODEL=z-ai/glm-5.3:free
    SUMMARY_MODEL=z-ai/glm-5.3:free
    FALLBACK_MODEL=openrouter/free
    ```

Then restart the services that read it:

```bash
docker compose up -d --force-recreate web worker-ingest worker-turns worker-send worker-maintenance beat
```

!!! tip "Keep usage small"
    Each lead reply is one model turn, roughly 20k input tokens with a small model. Use the offline stand-in while you click around, and a real model for the moments that matter.

!!! warning "Free models are unreliable for tool calling"
    Free OpenRouter models are slow, rate-limited and sometimes never call a tool. The harness copes (it retries, then hands off with a specific reason), but expect holding messages.

## Check it works

1. Send a message from the demo view.
2. Open the assistant's reply and press **Why?** to see the tools it called.
3. Open **Health** in the staff UI to see run outcomes.

## Notes by provider

- **Anthropic:** the adapter does not send `temperature` (newer models reject it) and always answers every tool call, as the API requires.
- **Any provider:** model names are configuration, never constants. See [Configuration](../reference/configuration.md).
