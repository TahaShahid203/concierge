# HTTP API

!!! info "Generated"
    Generated from the OpenAPI schema (`manage.py spectacular`). The staff UI is the main client. The interactive schema is served by the running backend.

All endpoints require a staff session unless noted. Writes go through the service layer, which enforces state machines and writes audit entries.

## areas

| Method | Path | Notes |
|---|---|---|
| `GET` | `/api/areas/` | Every UI create/update/delete is audited. Deletes go through service functions (soft delete + cascade). |
| `POST` | `/api/areas/` | Every UI create/update/delete is audited. Deletes go through service functions (soft delete + cascade). |
| `DELETE` | `/api/areas/{id}/` | Every UI create/update/delete is audited. Deletes go through service functions (soft delete + cascade). |
| `GET` | `/api/areas/{id}/` | Every UI create/update/delete is audited. Deletes go through service functions (soft delete + cascade). |
| `PATCH` | `/api/areas/{id}/` | Every UI create/update/delete is audited. Deletes go through service functions (soft delete + cascade). |
| `PUT` | `/api/areas/{id}/` | Every UI create/update/delete is audited. Deletes go through service functions (soft delete + cascade). |

## assistant

| Method | Path | Notes |
|---|---|---|
| `POST` | `/api/assistant/actions/{action_id}/{decision}/` |  |
| `DELETE` | `/api/assistant/messages/` | The signed-in staff member's private chat with the operations assistant. |
| `GET` | `/api/assistant/messages/` | The signed-in staff member's private chat with the operations assistant. |
| `POST` | `/api/assistant/messages/` | The signed-in staff member's private chat with the operations assistant. |

## audit

| Method | Path | Notes |
|---|---|---|
| `GET` | `/api/audit/` |  |

## auth

| Method | Path | Notes |
|---|---|---|
| `GET` | `/api/auth/csrf/` |  |
| `POST` | `/api/auth/login/` |  |
| `POST` | `/api/auth/logout/` |  |
| `GET` | `/api/auth/me/` |  |

## conversations

| Method | Path | Notes |
|---|---|---|
| `GET` | `/api/conversations/` |  |
| `POST` | `/api/conversations/start/` | Message a new or existing number first. A new number becomes a lead; the assistant takes it from there. |
| `GET` | `/api/conversations/{id}/` |  |
| `POST` | `/api/conversations/{id}/close/` |  |
| `POST` | `/api/conversations/{id}/hand_back/` |  |
| `POST` | `/api/conversations/{id}/instructions/` |  |
| `POST` | `/api/conversations/{id}/instructions/{instruction_id}/revoke/` |  |
| `GET` | `/api/conversations/{id}/messages/` |  |
| `POST` | `/api/conversations/{id}/read/` |  |
| `POST` | `/api/conversations/{id}/reply/` | Staff message to the lead. A leading '@agent' is routed to an INTERNAL instruction instead, server-side. |
| `POST` | `/api/conversations/{id}/respond_now/` |  |
| `PUT` | `/api/conversations/{id}/summary/` |  |
| `POST` | `/api/conversations/{id}/take_over/` |  |

## documents

| Method | Path | Notes |
|---|---|---|
| `GET` | `/api/documents/` | Every UI create/update/delete is audited. Deletes go through service functions (soft delete + cascade). |
| `POST` | `/api/documents/` | Every UI create/update/delete is audited. Deletes go through service functions (soft delete + cascade). |
| `POST` | `/api/documents/reindex/` | Every UI create/update/delete is audited. Deletes go through service functions (soft delete + cascade). |
| `DELETE` | `/api/documents/{id}/` | Every UI create/update/delete is audited. Deletes go through service functions (soft delete + cascade). |
| `GET` | `/api/documents/{id}/` | Every UI create/update/delete is audited. Deletes go through service functions (soft delete + cascade). |
| `PATCH` | `/api/documents/{id}/` | Every UI create/update/delete is audited. Deletes go through service functions (soft delete + cascade). |
| `PUT` | `/api/documents/{id}/` | Every UI create/update/delete is audited. Deletes go through service functions (soft delete + cascade). |

## events

| Method | Path | Notes |
|---|---|---|
| `GET` | `/api/events/` |  |
| `POST` | `/api/events/replay/` |  |

## forms

| Method | Path | Notes |
|---|---|---|
| `GET` | `/api/forms/qualification/` |  |

## geocode

| Method | Path | Notes |
|---|---|---|
| `GET` | `/api/geocode/` | ?q=address text, or ?lat=&lng= for a dropped pin. Used by the listing form's map. |

## handoffs

| Method | Path | Notes |
|---|---|---|
| `GET` | `/api/handoffs/` |  |
| `GET` | `/api/handoffs/{id}/` |  |

## health

| Method | Path | Notes |
|---|---|---|
| `GET` | `/api/health/` |  |

## leads

| Method | Path | Notes |
|---|---|---|
| `GET` | `/api/leads/` | Every UI create/update/delete is audited. Deletes go through service functions (soft delete + cascade). |
| `POST` | `/api/leads/` | Every UI create/update/delete is audited. Deletes go through service functions (soft delete + cascade). |
| `DELETE` | `/api/leads/{id}/` | Every UI create/update/delete is audited. Deletes go through service functions (soft delete + cascade). |
| `GET` | `/api/leads/{id}/` | Every UI create/update/delete is audited. Deletes go through service functions (soft delete + cascade). |
| `PATCH` | `/api/leads/{id}/` | Every UI create/update/delete is audited. Deletes go through service functions (soft delete + cascade). |
| `PUT` | `/api/leads/{id}/` | Every UI create/update/delete is audited. Deletes go through service functions (soft delete + cascade). |
| `GET` | `/api/leads/{id}/delete-impact/` | Every UI create/update/delete is audited. Deletes go through service functions (soft delete + cascade). |
| `POST` | `/api/leads/{id}/do-not-message/` | Every UI create/update/delete is audited. Deletes go through service functions (soft delete + cascade). |
| `POST` | `/api/leads/{id}/forget/` | Every UI create/update/delete is audited. Deletes go through service functions (soft delete + cascade). |

## listings

| Method | Path | Notes |
|---|---|---|
| `GET` | `/api/listings/` | Every UI create/update/delete is audited. Deletes go through service functions (soft delete + cascade). |
| `POST` | `/api/listings/` | Every UI create/update/delete is audited. Deletes go through service functions (soft delete + cascade). |
| `DELETE` | `/api/listings/{id}/` | Every UI create/update/delete is audited. Deletes go through service functions (soft delete + cascade). |
| `GET` | `/api/listings/{id}/` | Every UI create/update/delete is audited. Deletes go through service functions (soft delete + cascade). |
| `PATCH` | `/api/listings/{id}/` | Every UI create/update/delete is audited. Deletes go through service functions (soft delete + cascade). |
| `PUT` | `/api/listings/{id}/` | Every UI create/update/delete is audited. Deletes go through service functions (soft delete + cascade). |
| `GET` | `/api/listings/{id}/delete-impact/` | Every UI create/update/delete is audited. Deletes go through service functions (soft delete + cascade). |

## runs

| Method | Path | Notes |
|---|---|---|
| `GET` | `/api/runs/` |  |
| `GET` | `/api/runs/{id}/` |  |

## schema

| Method | Path | Notes |
|---|---|---|
| `GET` | `/api/schema/` | OpenApi3 schema for this API. Format can be selected via content negotiation. |

## settings

| Method | Path | Notes |
|---|---|---|
| `GET` | `/api/settings/` |  |
| `PUT` | `/api/settings/` |  |

## sim

| Method | Path | Notes |
|---|---|---|
| `POST` | `/api/sim/clock/` | Dev/demo only: advance time, then run the sweepers that react to time passing. |
| `GET` | `/api/sim/history/` |  |
| `POST` | `/api/sim/receipt/` |  |
| `POST` | `/api/sim/send/` | The simulator sends correctly SIGNED webhooks to the real edge, so every code path is the real one. |

## staff

| Method | Path | Notes |
|---|---|---|
| `GET` | `/api/staff/` | Every UI create/update/delete is audited. Deletes go through service functions (soft delete + cascade). |
| `POST` | `/api/staff/` | Every UI create/update/delete is audited. Deletes go through service functions (soft delete + cascade). |
| `DELETE` | `/api/staff/{id}/` | Every UI create/update/delete is audited. Deletes go through service functions (soft delete + cascade). |
| `GET` | `/api/staff/{id}/` | Every UI create/update/delete is audited. Deletes go through service functions (soft delete + cascade). |
| `PATCH` | `/api/staff/{id}/` | Every UI create/update/delete is audited. Deletes go through service functions (soft delete + cascade). |
| `PUT` | `/api/staff/{id}/` | Every UI create/update/delete is audited. Deletes go through service functions (soft delete + cascade). |
| `GET` | `/api/staff/{id}/delete-impact/` | Every UI create/update/delete is audited. Deletes go through service functions (soft delete + cascade). |

## viewing-requests

| Method | Path | Notes |
|---|---|---|
| `GET` | `/api/viewing-requests/` |  |
| `GET` | `/api/viewing-requests/{id}/` |  |
| `POST` | `/api/viewing-requests/{id}/cancel/` |  |
| `POST` | `/api/viewing-requests/{id}/conflicts/` | Live warnings for the offer form (listing overlaps and the host's other viewings). |
| `POST` | `/api/viewing-requests/{id}/offer/` |  |

## viewings

| Method | Path | Notes |
|---|---|---|
| `GET` | `/api/viewings/` | Open houses are created here. Private viewings are created by the negotiation, not by hand. |
| `POST` | `/api/viewings/` | Open houses are created here. Private viewings are created by the negotiation, not by hand. |
| `DELETE` | `/api/viewings/{id}/` | Open houses are created here. Private viewings are created by the negotiation, not by hand. |
| `GET` | `/api/viewings/{id}/` | Open houses are created here. Private viewings are created by the negotiation, not by hand. |
| `PATCH` | `/api/viewings/{id}/` | Open houses are created here. Private viewings are created by the negotiation, not by hand. |
| `PUT` | `/api/viewings/{id}/` | Open houses are created here. Private viewings are created by the negotiation, not by hand. |
| `GET` | `/api/viewings/{id}/delete-impact/` | Open houses are created here. Private viewings are created by the negotiation, not by hand. |
