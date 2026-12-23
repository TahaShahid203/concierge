# Start a chat and capture leads

Most chats start when a lead writes in. You can also start one yourself, and the assistant gathers the lead's details either way.

## Message a number first

1. In the **Inbox**, press **New chat**.
2. Enter the phone number (any format; it is stored as `+14155550123`) and, optionally, a name.
3. Choose who writes the first message:
    - **Assistant opens**: it greets the lead, says you are reaching out, and asks what kind of home they want. It does not thank them for contacting you, because they did not.
    - **I write it**: your text goes out as the team.
4. Press **Start chat**. A new number becomes a lead. If the number already exists, the existing conversation is used. A number that has opted out is refused.

The assistant stays in charge in both cases and carries on when the lead replies. You can take over at any time.

!!! warning "Real WhatsApp"
    A first message to someone who has not written to you in the last 24 hours must be an approved template message. The demo simulates delivery, so it is not enforced here.

## Text from a new number in the simulator

On the **Demo** page, the **New number** bar under the simulator header lets you play a lead from any number. The first message creates the lead, and the dropdown lists leads straight from the database, so a new one appears as soon as it exists.

## How the assistant learns about a new lead

A lead who writes in cold is only a phone number. The assistant fills in the record as the lead reveals things:

| Order | Field | Notes |
|---|---|---|
| 1 | Name | "What should I call you?" Asked first when the name is unknown. |
| 2-5 | Budget, bedrooms, area, timeline | The qualifying questions. |

Rules the code enforces, not the model:

- It answers the lead's question first, then asks **at most one** of these per reply.
- It asks each field **at most twice**, never twice in a row, and stops when the lead declines.
- It never asks about income, financing, credit, ID or bank details.
- Every saved detail must quote the lead's own words, and staff can see and edit the result under **Leads**.
- Qualification (new, qualifying, qualified) is computed by code from the fields, never set by the model.
