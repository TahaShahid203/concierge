# 0008. All writes go through services; the React app does all CRUD

Status: accepted

## Context
Soft deletes, cascades and state machines are business rules; Django admin writes would bypass them.

## Decision
Every operational screen is in React, backed by DRF viewsets that call service functions. Deletes show a cascade preview and are audited. Admin is read-only debugging.

## Rejected
Django admin for CRUD.

## Trade-off
More screens to build; one consistent set of rules.
