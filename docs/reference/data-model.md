# Data model

!!! info "Generated"
    Generated from the Django models by `manage.py gen_docs`.

![Entity relationship diagram](../img/erd.svg)

25 models. Conventions: singular names, uppercase enum values enforced by `CHECK` constraints, soft deletes on records people care about, and Postgres exclusion constraints so overlapping viewings are impossible even under a race.

## AuditEntry

App: `core`

| Field | Type |
|---|---|
| `id` (pk) | BigAutoField |
| `action` | CharField |
| `model` | CharField |
| `object_id` | CharField |
| `changes` | JSONField |
| `created_at` | DateTimeField |

Relations: `staff` → **Staff**

## AgencySettings

App: `core`

| Field | Type |
|---|---|
| `id` (pk) | BigAutoField |
| `agency_name` | CharField |
| `tone` | CharField |
| `timezone` | CharField |
| `business_hours` | JSONField |
| `handoff_due_minutes` | PositiveSmallIntegerField |
| `viewing_staff_due_minutes` | PositiveSmallIntegerField |
| `updated_at` | DateTimeField |

Relations: `updated_by` → **Staff**

## Staff

App: `people`

| Field | Type |
|---|---|
| `id` (pk) | BigAutoField |
| `password` | CharField |
| `last_login` | DateTimeField |
| `is_superuser` | BooleanField |
| `created_at` | DateTimeField |
| `updated_at` | DateTimeField |
| `deleted_at` | DateTimeField |
| `email` | EmailField |
| `name` | CharField |
| `display_name` | CharField |
| `public_phone` | CharField |
| `public_email` | EmailField |
| `share_contact_with_leads` | BooleanField |
| `is_staff` | BooleanField |
| `is_active` | BooleanField |
| `groups` | ManyToManyField |
| `user_permissions` | ManyToManyField |

## Lead

App: `people`

| Field | Type |
|---|---|
| `id` (pk) | BigAutoField |
| `created_at` | DateTimeField |
| `updated_at` | DateTimeField |
| `deleted_at` | DateTimeField |
| `phone_number` | CharField |
| `name` | CharField |
| `email` | EmailField |
| `budget_min` | BigIntegerField |
| `budget_max` | BigIntegerField |
| `bedrooms_min` | PositiveSmallIntegerField |
| `timeline` | CharField |
| `qualification` | CharField |
| `qualification_reason` | CharField |
| `is_opted_out` | BooleanField |
| `crm_external_id` | CharField |
| `form_sent_at` | DateTimeField |
| `asked_counts` | JSONField |
| `declined_fields` | ArrayField |
| `facts_updated_at` | DateTimeField |
| `areas_wanted` | ManyToManyField |

## ConsentEvent

App: `people`

| Field | Type |
|---|---|
| `id` (pk) | BigAutoField |
| `phone_number` | CharField |
| `event_type` | CharField |
| `keyword` | CharField |
| `source` | CharField |
| `reason` | CharField |
| `created_at` | DateTimeField |

Relations: `lead` → **Lead**, `message` → **Message**, `recorded_by` → **Staff**

## Area

App: `catalog`

| Field | Type |
|---|---|
| `id` (pk) | BigAutoField |
| `created_at` | DateTimeField |
| `updated_at` | DateTimeField |
| `deleted_at` | DateTimeField |
| `name` | CharField |
| `slug` | SlugField |

## Listing

App: `catalog`

| Field | Type |
|---|---|
| `id` (pk) | BigAutoField |
| `created_at` | DateTimeField |
| `updated_at` | DateTimeField |
| `deleted_at` | DateTimeField |
| `ref` | CharField |
| `title` | CharField |
| `address_line` | CharField |
| `city` | CharField |
| `latitude` | FloatField |
| `longitude` | FloatField |
| `property_type` | CharField |
| `bedrooms` | PositiveSmallIntegerField |
| `bathrooms` | PositiveSmallIntegerField |
| `floor_area_sqm` | PositiveIntegerField |
| `price` | BigIntegerField |
| `currency` | CharField |
| `status` | CharField |
| `description` | TextField |
| `features` | ArrayField |
| `available_from` | DateField |
| `access_method` | CharField |
| `access_info` | TextField |
| `access_secret` | TextField |

Relations: `area` → **Area**

## Document

App: `catalog`

| Field | Type |
|---|---|
| `id` (pk) | BigAutoField |
| `created_at` | DateTimeField |
| `updated_at` | DateTimeField |
| `deleted_at` | DateTimeField |
| `kind` | CharField |
| `title` | CharField |
| `body` | TextField |
| `content_hash` | CharField |

## Chunk

App: `catalog`

| Field | Type |
|---|---|
| `id` (pk) | BigAutoField |
| `created_at` | DateTimeField |
| `updated_at` | DateTimeField |
| `ord` | PositiveSmallIntegerField |
| `text` | TextField |
| `embedding` | VectorField |
| `embedding_model` | CharField |

Relations: `document` → **Document**, `listing` → **Listing**

## Conversation

App: `conversations`

| Field | Type |
|---|---|
| `id` (pk) | BigAutoField |
| `created_at` | DateTimeField |
| `updated_at` | DateTimeField |
| `deleted_at` | DateTimeField |
| `channel` | CharField |
| `status` | CharField |
| `message_count` | PositiveIntegerField |
| `unread_count` | PositiveIntegerField |
| `last_message_at` | DateTimeField |
| `last_message_preview` | CharField |
| `last_inbound_at` | DateTimeField |
| `closed_at` | DateTimeField |
| `turn_due_at` | DateTimeField |
| `lease_owner` | CharField |
| `lease_expires_at` | DateTimeField |

Relations: `lead` → **Lead**, `assigned_to` → **Staff**

## Message

App: `conversations`

| Field | Type |
|---|---|
| `id` (pk) | BigAutoField |
| `direction` | CharField |
| `sender` | CharField |
| `content_type` | CharField |
| `payload` | JSONField |
| `body` | TextField |
| `provider_message_id` | CharField |
| `status` | CharField |
| `send_attempts` | PositiveSmallIntegerField |
| `error` | TextField |
| `gate_outcome` | CharField |
| `created_at` | DateTimeField |

Relations: `conversation` → **Conversation**, `reply_to` → **Message**, `handled_by_run` → **AgentRun**, `produced_by_run` → **AgentRun**

## Handoff

App: `conversations`

| Field | Type |
|---|---|
| `id` (pk) | BigAutoField |
| `category` | CharField |
| `priority` | CharField |
| `raised_by` | CharField |
| `lead_wants` | TextField |
| `already_done` | TextField |
| `human_must_do` | TextField |
| `context` | JSONField |
| `due_at` | DateTimeField |
| `overdue_notified_at` | DateTimeField |
| `resolution_note` | TextField |
| `resolved_at` | DateTimeField |
| `created_at` | DateTimeField |

Relations: `conversation` → **Conversation**, `resolved_by` → **Staff**

## ConversationListing

App: `conversations`

| Field | Type |
|---|---|
| `id` (pk) | BigAutoField |
| `handle` | PositiveSmallIntegerField |
| `status` | CharField |

Relations: `conversation` → **Conversation**, `listing` → **Listing**, `first_pitched_message` → **Message**, `last_mentioned_message` → **Message**

## StaffInstruction

App: `conversations`

| Field | Type |
|---|---|
| `id` (pk) | BigAutoField |
| `text` | CharField |
| `status` | CharField |
| `expires_at` | DateTimeField |
| `revoked_at` | DateTimeField |
| `created_at` | DateTimeField |
| `access_secret_listings` | ManyToManyField |

Relations: `conversation` → **Conversation**, `staff` → **Staff**, `revoked_by` → **Staff**

## ConversationSummary

App: `conversations`

| Field | Type |
|---|---|
| `id` (pk) | BigAutoField |
| `text` | TextField |
| `source` | CharField |
| `model` | CharField |
| `prompt_version` | CharField |
| `created_at` | DateTimeField |

Relations: `conversation` → **Conversation**, `through_message` → **Message**, `created_by` → **Staff**

## Viewing

App: `viewings`

| Field | Type |
|---|---|
| `id` (pk) | BigAutoField |
| `created_at` | DateTimeField |
| `updated_at` | DateTimeField |
| `deleted_at` | DateTimeField |
| `viewing_type` | CharField |
| `starts_at` | DateTimeField |
| `ends_at` | DateTimeField |
| `capacity` | PositiveSmallIntegerField |
| `status` | CharField |

Relations: `listing` → **Listing**, `host` → **Staff**

## Booking

App: `viewings`

| Field | Type |
|---|---|
| `id` (pk) | BigAutoField |
| `created_at` | DateTimeField |
| `updated_at` | DateTimeField |
| `status` | CharField |
| `idempotency_key` | CharField |

Relations: `viewing` → **Viewing**, `lead` → **Lead**

## ViewingRequest

App: `viewings`

| Field | Type |
|---|---|
| `id` (pk) | BigAutoField |
| `created_at` | DateTimeField |
| `updated_at` | DateTimeField |
| `deleted_at` | DateTimeField |
| `viewing_type` | CharField |
| `lead_preference` | CharField |
| `status` | CharField |
| `round` | PositiveSmallIntegerField |
| `staff_due_at` | DateTimeField |
| `overdue_notified_at` | DateTimeField |
| `reminder_sent_at` | DateTimeField |
| `expires_at` | DateTimeField |
| `confirmation_sent_at` | DateTimeField |
| `booking_notified_at` | DateTimeField |

Relations: `conversation` → **Conversation**, `lead` → **Lead**, `listing` → **Listing**, `viewing` → **Viewing**, `booking` → **Booking**

## ViewingOffer

App: `viewings`

| Field | Type |
|---|---|
| `id` (pk) | BigAutoField |
| `created_at` | DateTimeField |
| `updated_at` | DateTimeField |
| `proposed_by` | CharField |
| `starts_at` | DateTimeField |
| `ends_at` | DateTimeField |
| `status` | CharField |
| `round` | PositiveSmallIntegerField |

Relations: `request` → **ViewingRequest**, `staff` → **Staff**

## InboundEvent

App: `ingest`

| Field | Type |
|---|---|
| `id` (pk) | BigAutoField |
| `provider` | CharField |
| `provider_event_id` | CharField |
| `payload` | JSONField |
| `status` | CharField |
| `attempts` | PositiveSmallIntegerField |
| `next_attempt_at` | DateTimeField |
| `last_error` | TextField |
| `received_at` | DateTimeField |
| `processed_at` | DateTimeField |

Relations: `message` → **Message**

## AgentRun

App: `agent`

| Field | Type |
|---|---|
| `id` (pk) | BigAutoField |
| `trigger` | CharField |
| `attempt` | PositiveSmallIntegerField |
| `model` | CharField |
| `prompt_version` | CharField |
| `prompt_modules` | JSONField |
| `context_tokens` | PositiveIntegerField |
| `state_snapshot` | JSONField |
| `input_tokens` | PositiveIntegerField |
| `output_tokens` | PositiveIntegerField |
| `cost_usd` | DecimalField |
| `latency_ms` | PositiveIntegerField |
| `outcome` | CharField |
| `error_code` | CharField |
| `error` | TextField |
| `intents` | ArrayField |
| `unresolved_intents` | ArrayField |
| `started_at` | DateTimeField |
| `finished_at` | DateTimeField |
| `instructions_used` | ManyToManyField |

Relations: `conversation` → **Conversation**, `summary` → **ConversationSummary**

## ToolCall

App: `agent`

| Field | Type |
|---|---|
| `id` (pk) | BigAutoField |
| `seq` | PositiveSmallIntegerField |
| `tool_name` | CharField |
| `arguments` | JSONField |
| `result` | JSONField |
| `status` | CharField |
| `rejection_reason` | CharField |
| `created_at` | DateTimeField |

Relations: `agent_run` → **AgentRun**

## StaffChatMessage

App: `agent`

| Field | Type |
|---|---|
| `id` (pk) | BigAutoField |
| `role` | CharField |
| `content` | TextField |
| `trace` | JSONField |
| `is_error` | BooleanField |
| `created_at` | DateTimeField |

Relations: `staff` → **Staff**, `reply_to` → **StaffChatMessage**

## ProposedAction

App: `agent`

| Field | Type |
|---|---|
| `id` (pk) | BigAutoField |
| `kind` | CharField |
| `payload` | JSONField |
| `summary` | TextField |
| `status` | CharField |
| `result` | TextField |
| `created_at` | DateTimeField |
| `resolved_at` | DateTimeField |

Relations: `staff` → **Staff**, `chat_message` → **StaffChatMessage**

## CRMSyncLog

App: `crm`

| Field | Type |
|---|---|
| `id` (pk) | BigAutoField |
| `adapter` | CharField |
| `operation` | CharField |
| `request` | JSONField |
| `response` | JSONField |
| `status` | CharField |
| `attempts` | PositiveSmallIntegerField |
| `last_error` | TextField |
| `created_at` | DateTimeField |

Relations: `lead` → **Lead**
