-- Structured content for rich pushes (Feishu card / Telegram HTML); text stays as the plain fallback.
ALTER TABLE outbox ADD COLUMN IF NOT EXISTS payload jsonb;
