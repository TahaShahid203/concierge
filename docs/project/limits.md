# Honest limits

What this project is, and what it is not.

!!! warning "Simulated"
    All data and the channel are simulated. There is no live SMS, no A2P registration, no production WhatsApp and no real clients or traffic. The real WhatsApp Flow adapter and Twilio's quoted-reply field were not run live; the simulator implements the same form flow.

## Quality claims

- **No real-model quality scores yet.** The eval numbers come from a rule-based stand-in and test the plumbing and the safety harness. A hand-run pass of about 25 turns on a real model found and fixed five bugs, but it is a check, not a score.
- **Free models** are slow, rate-limited and unreliable at tool calling.
- A model that never declares an intent cannot be caught by the intent check. Rolling summaries can drift.

## Behaviour

- Sending is at-least-once: a rare duplicate is possible.
- A webhook arriving while Postgres is down can be lost unless the sender retries.
- The staff assistant can quote old chat history and does not yet see which of its proposals were already approved.
- For-sale listings only, and one currency. Rentals are out of scope.
- Address suggestions use the free Photon service on OpenStreetMap data (US only, fair-use limits). Many US house numbers are missing, so the pin may land on the street. Fine for a demo; use a paid geocoder for volume.
- Messaging a lead first is not gated by WhatsApp's 24-hour rule or template approval, because delivery is simulated.
- Teammates have no invite email, password reset or roles.
- Removals notify through plain system messages. Changing a listing to sold or under offer does not notify anyone, and there is no restore button. See [Removing things](../concepts/removal.md).

## Testing

- There is no browser end-to-end suite yet. Python scripts (smoke, load, chaos) cover the journey, and the frontend has four smoke tests.
- Performance numbers are from one laptop. The development Postgres runs with `fsync` off for speed; never do that in production.
