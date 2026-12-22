# 0016 Create and edit forms are full pages; drawers and modals are for quick actions

**Status:** accepted · **Date:** 2026-12-22

## Context
Every create and edit form (listings, leads, knowledge, team, open houses) opened in a side drawer. A listing form has a map, about fifteen fields and a showings list, which is too much for a narrow panel that sits on top of the list: there was no room for the map, errors were easy to miss, and the form had no address of its own, so it could not be linked to or reloaded.

Design-system guidance points the same way. [Shopify](https://shopify.dev/docs/apps/design/user-experience/forms) recommends a dedicated page for editing a single entity and warns against large forms in modals. [Grafana](https://grafana.com/developers/saga/patterns/forms/) reserves modals for urgent tasks and uses full pages for complex, standalone forms. [Carbon](https://v10.carbondesignsystem.com/community/patterns/create-flows) offers modal, side panel, tearsheet and full page, and keeps the lighter containers for simple, short flows. [SAP Fiori](https://www.sap.com/design-system/fiori-design-web/v1-38/page-types/floorplans/create-page/usage) has a create-page floorplan for the same reason.

## Decision
- **Pages** for create and edit: `/listings/new`, `/listings/12`, and the same for leads, knowledge, team, and `/viewings/new`. Each has a breadcrumb back to the list, a centred form in sections, a sticky action bar (Cancel / Save) that shows "Unsaved changes", inline errors under the field with a scroll to the first one, a warning before discarding edits, a "Saved" notice on the list afterwards, and delete in a separate danger zone at the bottom with its impact listed.
- **Modal or panel** only for short, in-context actions: **New chat** (three fields) and **Offer times** (answers one waiting request, next to its conversation).

## Rejected
- *Keep drawers and widen them:* still hides the list's context behind a dimmed overlay, and still has no URL.
- *Multi-step wizard for listings:* the form is one coherent object; sections and a sticky bar are lighter than steps.

## Trade-off
Leaving the list loses the at-a-glance context a drawer kept. Breadcrumbs, the browser back button and the saved notice make the round trip short.
