# Data layout

Drop your fictional product's data here. The loaders look for these formats:

## `docs/` — Markdown product documentation
Any `*.md` file. Headers `#`, `##`, `###` define the section path used for retrieval-time citation. Example:

```
# Authentication
## API Keys
### Rotation
Customers can rotate API keys via the dashboard or `acme keys rotate`.
```

## `forum/` — JSON forum threads
One thread per `*.json` file:

```json
{
  "title": "How do I rotate API keys?",
  "question": "I want to rotate my API key without downtime...",
  "answers": [
    {
      "body": "Use `acme keys rotate --grace 24h` to keep the old key valid for 24h.",
      "author": "alice",
      "votes": 17,
      "accepted": true,
      "created_at": "2025-08-12"
    },
    {
      "body": "Just delete and recreate — fastest.",
      "author": "bob",
      "votes": 2,
      "accepted": false,
      "created_at": "2024-02-03"
    }
  ]
}
```

## `blogs/` — Markdown blog posts
Standard markdown with a `# Title` first line. Author/date metadata can live in frontmatter — extend `BlogLoader` if you want to parse it.
