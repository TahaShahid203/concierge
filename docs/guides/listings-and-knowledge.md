# Add listings and knowledge

The assistant answers from two places: the **listing** you enter and the **knowledge** documents. Anything it is not given, it says it will check with the team rather than guess.

## Add a listing

1. Open **Listings → Add**. This opens a full page (`/listings/new`); open any listing from the list to edit it on its own page. Required fields show their error under the field, the bar at the bottom shows "Unsaved changes", and delete lives in a "Delete this listing" section at the bottom.
2. Under **Location**, start typing the address and pick a suggestion (they appear as you type, and the box then shows the chosen address), or click the map to drop a pin. Street, city and area fill in from the map, so there is no area list to maintain. The pin can be dragged.
3. Fill in the home (type, bedrooms, bathrooms, price) and the **Details** box. Write one fact per line as a full sentence, for example `Pets: Cats and small dogs are allowed with a $300 deposit.` The text is split into searchable chunks one sentence at a time, so a line that makes sense on its own is found when a lead asks.
4. Under **Showings**, see every upcoming viewing for this listing (time, open house or private, how many have booked, host) and cancel one from there. To add an open house, pick a start time, length and capacity; it is created when you save. Private viewings are arranged in the inbox, because the assistant and the lead agree them there.

Use the **Map** toggle on the Listings page to see every pinned listing; click a pin to open it.

!!! info "Why there is no Areas page"
    The assistant searches by area, so every listing has one, but you never type it. It comes from the address: the map's neighbourhood, otherwise the city. See [ADR 0015](../adr/0015-areas-come-from-the-address.md).

## Delete one or many

On any list (listings, leads, knowledge, team), click the bin icon on a row to delete it, or tick several rows (or the box in the header for all) and press **Delete** in the bar that appears. Cancelling a viewing works the same way from the Viewings page.

The confirmation shows, before anything happens:

- **What else changes**: for example "1 confirmed booking is cancelled" or "1 chat they are handling goes back to the assistant".
- **Who will be told**, with a tick box ("Tell 3 people on WhatsApp", on by default) and the exact message. Anyone who opted out is listed as not told.
- **Hosts to tell yourself**, because teammates are not messaged automatically.

When it finishes, a report lists what was cancelled, who was told, who was not and why, and any hosts to contact. Every change is in the audit log (**Records**).

**Chats are never deleted.** Removing a lead closes their chat and makes it read-only, but it stays in the inbox's Closed tab with every message. Removing a listing tells the leads who had a booking, a request or were interested that it is gone, and cancels their viewings. The full rules and edge cases are in [Removing things](../concepts/removal.md).

**Don't ask me again.** When nothing else is affected (a knowledge entry, a lead with nothing booked), the confirmation offers a tick box to skip it next time for that list. It never skips a delete that touches other records or people. The choice is stored in your browser only; **Settings → Ask before deleting again** switches the confirmations back on.

## Add knowledge

**Knowledge → Add** has starter templates for an FAQ, rental policies and a neighbourhood guide. Edit the examples to match your agency and delete lines that do not apply. Facts that belong to one home go in that listing's Details; facts true everywhere go here.

!!! note "Address lookup"
    Suggestions come from Photon, a free service on OpenStreetMap data (US only, cached, requests wait until you pause typing). OpenStreetMap lacks many house numbers: if yours is missing, the street is found, your number is kept, and you drag the pin to the building. If the service is unreachable you can still place the pin and type the street and city.
