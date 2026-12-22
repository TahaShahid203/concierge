# Quickstart

**Goal:** run Concierge locally and follow one lead from a first message to a confirmed booking. About 10 minutes.

## Before you start

You need Docker (with Compose) and `make`. No API key is needed: a rule-based stand-in plays the model by default.

## 1. Start the stack

```bash
cp .env.example .env
make up
```

This starts Postgres, Redis, the web service, four workers, the scheduler, the staff UI, and loads the demo data. It takes a minute on first run.

??? note "What `make up` runs"
    `docker compose up -d --build`, then `manage.py seed_demo` (listings, documents, staff) and `seed_demo_chats` (four example conversations).

## 2. Open the staff inbox

Go to <http://localhost:5173> and sign in with `sara@maple.test` / `demo1234`.

You will see four demo conversations. **Dana Whitfield** is waiting for viewing times.

## 3. Open the demo view

Go to <http://localhost:5173/demo>. It shows a lead's simulated phone beside the staff inbox, so you can play both sides. Use **New number** to text as someone new: the number becomes a lead and its details fill in as you chat. To message a number first, use **New chat** in the inbox ([guide](../guides/start-a-chat.md)).

## 4. Be a lead

In the phone, send:

> Hi, I'm looking for a 2 bed under 400k

The assistant replies with real listings from the database, each with a handle like **L1**. Every price in the reply came from a tool result.

Now send:

> When can I visit L1, and how do I get in?

Two things happen: a **viewing request** appears in the staff inbox, and the assistant explains the access method without revealing the lockbox code.

## 5. Be staff

In the inbox, open the conversation and press **Offer times**. Choose a time and send. The lead receives the offer on the phone.

## 6. Finish the booking

As the lead, reply with the time you want. The system writes a confirmation message ("Please confirm: ... Reply YES"). Reply `yes`.

The booking is created **by code**, and only now does the assistant release the access code when asked.

!!! success "You have followed the whole loop"
    Lead message, agent, staff offer, lead choice, verified "yes", booking. Read [Life of a message](../concepts/message-lifecycle.md) to see what happened at each step.

## Try to break it

- Reply `yes but can we do 11:30?` to a confirmation. It will **not** book.
- Ask for the lockbox code before booking. It will refuse.
- Send `STOP`. You are unsubscribed and the assistant goes silent.

## Next

- [Use a real model](../guides/real-model.md)
- [Reset the demo](../guides/reset-demo.md)
- [How the agent harness works](../concepts/agent-harness.md)
