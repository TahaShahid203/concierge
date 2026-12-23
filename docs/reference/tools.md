# Agent tools

!!! info "Generated"
    This page is generated from the tool registry by `scripts/gen_reference.py`. Run `make docs` to refresh it.

The lead-facing agent has **17 tools** plus the terminal pseudo-tool `final_answer`. Tools are validated, scoped to the current lead, and offered to the model only when they make sense for the conversation's state. See [The agent harness](../concepts/agent-harness.md).

## `answer_confirmation`

Call when the lead replies to a pending confirmation. You do not supply the decision: the system judges the lead's actual words. If it is not a clear yes you will be told to ask again.

| Argument | Type | Required | Description |
|---|---|---|---|
| `request` | `string/null` | no | R ref when more than one confirmation is pending |

## `cancel_viewing`

Cancel the lead's own viewing request or booking. Staff are alerted. Safe to call twice.

| Argument | Type | Required | Description |
|---|---|---|---|
| `request` | `string` | yes |  |
| `reason` | `string` | no |  |

## `create_open_house` *(only while a staff instruction is active)*

Create an open house at a listing. ONLY when an active staff instruction names the exact day and time; never because a lead asked. Afterwards call request_viewing with viewing_type OPEN_HOUSE and the returned O ref.

| Argument | Type | Required | Description |
|---|---|---|---|
| `listing` | `string` | yes |  |
| `starts_at` | `string` | yes | Local time, e.g. 2026-12-30T14:00 |
| `duration_minutes` | `integer` | no |  |
| `capacity` | `integer` | no |  |

## `declare_intents`

MUST be your first call every turn. List everything the lead's new messages ask for, once each. target is the L/R ref when the intent is about one listing or request.

| Argument | Type | Required | Description |
|---|---|---|---|
| `intents` | `array` | yes |  |

## `get_access_info`

How a visitor gets into a property. The secret (codes) is only returned for a lead with a confirmed booking or a staff grant.

| Argument | Type | Required | Description |
|---|---|---|---|
| `listing` | `string` | yes |  |

## `get_listing`

Get live facts for one listing in the shortlist. Always use it before stating a price, size or status.

| Argument | Type | Required | Description |
|---|---|---|---|
| `listing` | `string` | yes | Listing ref such as L1 |

## `get_staff_contact`

Name (and phone/email only if the staff member allows it) of the person handling this lead.

## `get_viewing_status`

Status of the lead's viewing requests and bookings, in plain terms.

| Argument | Type | Required | Description |
|---|---|---|---|
| `request` | `string/null` | no |  |

## `handoff_to_human`

Pass the conversation to the team. Answer what you can first. Be specific in all three fields; generic text is rejected. The system writes the handoff line to the lead.

| Argument | Type | Required | Description |
|---|---|---|---|
| `category` | `LEAD_REQUESTED_HUMAN / COMPLAINT / PRICE_NEGOTIATION / QUESTION_OUTSIDE_SCOPE / ACCESS_PROBLEM / CONTACT_PREFERENCE` | yes |  |
| `lead_wants` | `string` | yes | Specifically what the lead wants |
| `already_done` | `string` | yes | What you already did or told them |
| `human_must_do` | `string` | yes | What the human must do next |

## `list_open_houses`

Upcoming open houses for a listing. Use it before request_viewing with viewing_type OPEN_HOUSE.

| Argument | Type | Required | Description |
|---|---|---|---|
| `listing` | `string` | yes |  |

## `offer_viewing_time` *(only while a staff instruction is active)*

Offer one 30-minute private viewing time for a request that is waiting for staff. ONLY when an active staff instruction names the exact day and time. The system messages the lead the offer itself.

| Argument | Type | Required | Description |
|---|---|---|---|
| `request` | `string` | yes | R ref of the lead's viewing request that is waiting for times |
| `starts_at` | `string` | yes | Local time, e.g. 2026-12-30T14:00 |

## `request_viewing`

Start arranging a viewing. PRIVATE asks the team for times; OPEN_HOUSE needs an O ref from list_open_houses. Safe to call twice. The system sends the confirmation message itself.

| Argument | Type | Required | Description |
|---|---|---|---|
| `listing` | `string` | yes |  |
| `viewing_type` | `PRIVATE / OPEN_HOUSE` | yes |  |
| `open_house` | `string/null` | no | O ref, required for OPEN_HOUSE |
| `preference` | `string` | no | The lead's own words about when |

## `respond_to_offer`

Record the lead's choice among times offered by the team, or that none work (with their preference).

| Argument | Type | Required | Description |
|---|---|---|---|
| `request` | `string` | yes |  |
| `action` | `ACCEPT_OFFER / REJECT_ALL` | yes |  |
| `offer` | `integer/null` | no | 1-based number of the time chosen |
| `note` | `string` | no |  |
| `counter_starts_at` | `string/null` | no | ISO local time the lead proposes, e.g. 2026-12-27T11:00 |

## `search_documents`

Search FAQ, policies, neighbourhood notes and listing descriptions. Empty means we have no information: say so and hand off.

| Argument | Type | Required | Description |
|---|---|---|---|
| `query` | `string` | yes |  |
| `scope` | `ANY / FAQ / POLICY / NEIGHBORHOOD / LISTING_DESCRIPTION` | no |  |
| `listing` | `string/null` | no |  |

## `search_listings`

Find available listings by filters. Use it whenever the lead wants to see properties. At least one filter is required. It returns at most 3 listings; mention every one it returns in your reply.

| Argument | Type | Required | Description |
|---|---|---|---|
| `max_price` | `integer/null` | no | Whole currency units, e.g. 400000 |
| `min_price` | `integer/null` | no |  |
| `bedrooms_min` | `integer/null` | no |  |
| `areas` | `array` | no | Area slugs |
| `property_type` | `string/null` | no |  |
| `features` | `array` | no |  |
| `text_query` | `string/null` | no | Free text such as 'quiet street, good for kids' |
| `limit` | `integer` | no |  |

## `send_qualification_form`

Offer the short preferences form instead of asking several questions. Say a friendly line about it in your reply.

## `update_lead`

Save facts the lead stated. Requires an exact quote as evidence. Never guess a value.

| Argument | Type | Required | Description |
|---|---|---|---|
| `evidence` | `string` | yes | An exact quote from the lead's messages supporting these values |
| `name` | `string/null` | no |  |
| `email` | `string/null` | no |  |
| `budget_min` | `integer/null` | no | Whole currency units |
| `budget_max` | `integer/null` | no | Whole currency units |
| `bedrooms_min` | `integer/null` | no |  |
| `areas` | `array/null` | no | Area slugs |
| `timeline` | `string/null` | no |  |
| `declined` | `array` | no |  |
