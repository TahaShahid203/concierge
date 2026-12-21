# Reset the demo

Restore clean demo data without touching your listings, documents or staff logins:

```bash
docker compose exec web python manage.py reset_demo --yes
```

This deletes conversations, leads, viewings, agent runs and staff chats, then reloads the four demo conversations and two open houses.

| Option | Effect |
|---|---|
| `--yes` | Required. Confirms you want to delete conversation data. |
| `--no-chats` | Leave the inbox empty instead of reloading the demo chats. |

!!! note "What is kept"
    Listings, documents, areas, agency settings and every staff account, including ones you created.
