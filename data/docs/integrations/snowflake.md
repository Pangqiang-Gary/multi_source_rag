# Snowflake Integration

Acme can stream events directly to Snowflake as a destination. The integration moved to GA in v3.

## Setup

1. In Snowflake, create a role and a dedicated user for Acme:

   ```sql
   CREATE ROLE acme_ingest;
   CREATE USER acme_user PASSWORD = '...' DEFAULT_ROLE = acme_ingest;
   GRANT USAGE ON WAREHOUSE acme_wh TO ROLE acme_ingest;
   GRANT USAGE ON DATABASE analytics TO ROLE acme_ingest;
   GRANT CREATE TABLE ON SCHEMA analytics.raw TO ROLE acme_ingest;
   ```

2. In Acme: Settings → Destinations → New → Snowflake. Provide account locator, warehouse, database, schema, user, and password (or key-pair auth).

3. Acme creates a table per event type (e.g. `analytics.raw.message_created`) and streams via Snowpipe. Tables are auto-created on first event but you can pre-create them with the schema in [Schema reference](#schema-reference).

## Delivery semantics

The Snowflake destination is **at-least-once**. Messages carry a unique `event_id` — deduplicate downstream with `QUALIFY ROW_NUMBER() OVER (PARTITION BY event_id ORDER BY _loaded_at DESC) = 1`.

## Backfills

Historical backfills are supported via `acme destinations backfill --start <ts> --end <ts>`. Backfills are throttled to 100k events/minute to avoid impacting your warehouse.

## Schema reference

Every table includes these system columns:

| Column | Type | Notes |
|---|---|---|
| `event_id` | STRING | Unique per event |
| `_received_at` | TIMESTAMP_NTZ | When Acme received the event |
| `_loaded_at` | TIMESTAMP_NTZ | When Snowpipe loaded it |
| `payload` | VARIANT | Original event body |
