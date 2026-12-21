# Configuration

Everything is configured with environment variables. Copy `.env.example` to `.env`; real secrets never go in git.

!!! info "Generated"
    The table comes from `.env.example`.

| Variable | Example value | What it does |
|---|---|---|
| `DJANGO_SETTINGS_MODULE` | `config.settings.dev` | Which settings module to load (`config.settings.dev` locally). |
| `SECRET_KEY` | `change-me-dev-only` | Django secret. Never commit a real one. |
| `DEBUG` | `1` | Debug mode (dev only). |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1,web` | Comma-separated host names Django accepts. |
| `DATABASE_URL` | `postgres://concierge:concierge@db:5432/concierge` | Postgres connection string (needs pgvector). |
| `REDIS_URL` | `redis://redis:6379/0` | Redis for queues, locks and the channel layer. |
| `CHANNEL` | `SIMULATOR` | `SIMULATOR` (default) or `TWILIO_WHATSAPP`. |
| `SIMULATOR_SECRET` | `dev-simulator-secret` | Signing secret for the built-in WhatsApp simulator. |
| `TWILIO_AUTH_TOKEN` | `(empty)` | Twilio auth token (only with `CHANNEL=TWILIO_WHATSAPP`). |
| `TWILIO_ACCOUNT_SID` | `(empty)` | Twilio account SID. |
| `TWILIO_WHATSAPP_FROM` | `(empty)` | Sender number, `whatsapp:+...`. |
| `LLM_PROVIDER` | `FAKE` | `FAKE` (rule-based stand-in), `OPENROUTER` or `ANTHROPIC`. |
| `OPENROUTER_API_KEY` | `(empty)` | Key for OpenRouter. Free models work, slowly. |
| `ANTHROPIC_API_KEY` | `(empty)` | Key for the Anthropic API. |
| `AGENT_MODEL` | `google/gemma-4-31b-it:free` | Model for the lead-facing agent and the staff assistant. |
| `CLASSIFIER_MODEL` | `google/gemma-4-31b-it:free` | Model for the confirmation classifier. |
| `SUMMARY_MODEL` | `google/gemma-4-31b-it:free` | Model for rolling conversation summaries. |
| `JUDGE_MODEL` | `google/gemma-4-31b-it:free` | Model used by the eval judge. |
| `FALLBACK_MODEL` | `(empty)` | Tried after repeated failures. Empty disables it. |
| `EMBEDDING_MODEL` | `BAAI/bge-small-en-v1.5` | Embedding model name (prose search only). |
| `EMBEDDER` | `HASH` | `HASH` (offline, deterministic) or a real embedder. |
| `SIM_CLOCK_ENABLED` | `1` | Lets the demo UI move time forward. |
| `SIMULATOR_UI_ENABLED` | `1` | Serve the simulator UI. |
| `INTERNAL_BASE_URL` | `http://localhost:8000` | How workers reach the web service. |
| `PUBLIC_BASE_URL` | `http://localhost:8000` | Public URL used in generated links. |

!!! tip "Models are config, never constants"
    Every model role (agent, classifier, summary, judge, fallback) is its own variable, so you can change provider or model without touching code.
