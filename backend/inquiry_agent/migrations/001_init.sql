CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- Key/value settings edited from the web UI. Secrets live here too; the DB is
-- only reachable inside the compose network.
CREATE TABLE settings (
    key         text PRIMARY KEY,
    value       jsonb NOT NULL,
    updated_at  timestamptz NOT NULL DEFAULT now()
);

-- Per-folder IMAP cursor. We track UIDs instead of the UNSEEN flag so mail
-- that a person opens in Outlook before the poll still gets processed.
CREATE TABLE mailbox_state (
    folder       text PRIMARY KEY,
    uidvalidity  bigint NOT NULL,
    last_uid     bigint NOT NULL,
    updated_at   timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE emails (
    id              bigserial PRIMARY KEY,
    folder          text NOT NULL,
    uidvalidity     bigint NOT NULL,
    uid             bigint NOT NULL,
    message_id      text NOT NULL,
    references_ids  text[] NOT NULL DEFAULT '{}',
    from_name       text NOT NULL DEFAULT '',
    from_email      text NOT NULL DEFAULT '',
    to_emails       text[] NOT NULL DEFAULT '{}',
    cc_emails       text[] NOT NULL DEFAULT '{}',
    reply_to        text NOT NULL DEFAULT '',
    subject         text NOT NULL DEFAULT '',
    sent_at         timestamptz,
    received_at     timestamptz NOT NULL DEFAULT now(),
    body_text       text NOT NULL DEFAULT '',
    attachments     text[] NOT NULL DEFAULT '{}',
    raw_path        text,
    size_bytes      integer NOT NULL DEFAULT 0,
    -- pending -> analyzing -> done | failed ; skipped never goes to the AI
    status          text NOT NULL DEFAULT 'pending',
    skip_reason     text,
    attempts        integer NOT NULL DEFAULT 0,
    next_attempt_at timestamptz NOT NULL DEFAULT now(),
    last_error      text,
    category        text,
    is_valuable     boolean,
    is_inquiry      boolean,
    confidence      text,
    subject_zh      text,
    summary_zh      text,
    analysis        jsonb,
    used_fallback   boolean NOT NULL DEFAULT false,
    analyzed_at     timestamptz,
    thread_ticket_id bigint,
    UNIQUE (folder, uidvalidity, uid)
);
CREATE INDEX emails_message_id_idx ON emails (message_id);
CREATE INDEX emails_received_idx ON emails (received_at DESC);
CREATE INDEX emails_category_idx ON emails (category, received_at DESC);
CREATE INDEX emails_from_idx ON emails (lower(from_email));
CREATE INDEX emails_queue_idx ON emails (next_attempt_at) WHERE status = 'pending';
CREATE INDEX emails_subject_trgm ON emails USING gin (subject gin_trgm_ops);

CREATE TABLE companies (
    id             bigserial PRIMARY KEY,
    dedupe_key     text NOT NULL UNIQUE,
    name           text NOT NULL DEFAULT '',
    domain         text,
    country        text NOT NULL DEFAULT '',
    category       text,
    main_products  text[] NOT NULL DEFAULT '{}',
    website        text NOT NULL DEFAULT '',
    description    text NOT NULL DEFAULT '',
    notes          text NOT NULL DEFAULT '',
    email_count    integer NOT NULL DEFAULT 0,
    search_text    text NOT NULL DEFAULT '',
    first_seen_at  timestamptz NOT NULL DEFAULT now(),
    last_seen_at   timestamptz NOT NULL DEFAULT now(),
    created_at     timestamptz NOT NULL DEFAULT now(),
    updated_at     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX companies_last_seen_idx ON companies (last_seen_at DESC);
CREATE INDEX companies_category_idx ON companies (category);
CREATE INDEX companies_country_idx ON companies (country);
CREATE INDEX companies_search_trgm ON companies USING gin (search_text gin_trgm_ops);

CREATE TABLE contacts (
    id             bigserial PRIMARY KEY,
    email          text NOT NULL,
    name           text NOT NULL DEFAULT '',
    title          text NOT NULL DEFAULT '',
    company_id     bigint REFERENCES companies(id) ON DELETE SET NULL,
    country        text NOT NULL DEFAULT '',
    phones         text[] NOT NULL DEFAULT '{}',
    category       text,
    source         text NOT NULL DEFAULT 'sender',
    notes          text NOT NULL DEFAULT '',
    sent_count     integer NOT NULL DEFAULT 0,
    cc_count       integer NOT NULL DEFAULT 0,
    search_text    text NOT NULL DEFAULT '',
    first_seen_at  timestamptz NOT NULL DEFAULT now(),
    last_seen_at   timestamptz NOT NULL DEFAULT now(),
    created_at     timestamptz NOT NULL DEFAULT now(),
    updated_at     timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX contacts_email_uq ON contacts (lower(email));
CREATE INDEX contacts_company_idx ON contacts (company_id);
CREATE INDEX contacts_last_seen_idx ON contacts (last_seen_at DESC);
CREATE INDEX contacts_category_idx ON contacts (category);
CREATE INDEX contacts_country_idx ON contacts (country);
CREATE INDEX contacts_search_trgm ON contacts USING gin (search_text gin_trgm_ops);

-- Which contacts appeared on which email, and in what role (from/to/cc/signature).
CREATE TABLE email_contacts (
    email_id    bigint NOT NULL REFERENCES emails(id) ON DELETE CASCADE,
    contact_id  bigint NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    role        text NOT NULL,
    PRIMARY KEY (email_id, contact_id, role)
);
CREATE INDEX email_contacts_contact_idx ON email_contacts (contact_id, role);

CREATE SEQUENCE ticket_no_seq;
CREATE TABLE tickets (
    id           bigserial PRIMARY KEY,
    ticket_no    integer NOT NULL UNIQUE DEFAULT nextval('ticket_no_seq'),
    email_id     bigint NOT NULL UNIQUE REFERENCES emails(id) ON DELETE CASCADE,
    -- pending_review -> sending -> replied | error ; or skipped
    status       text NOT NULL DEFAULT 'pending_review',
    created_at   timestamptz NOT NULL DEFAULT now(),
    decided_at   timestamptz,
    decided_via  text,
    replied_at   timestamptz,
    reply_to     text,
    reply_cc     text,
    last_error   text
);
CREATE INDEX tickets_status_idx ON tickets (status, created_at DESC);

-- Outgoing chat notifications; retried until delivered so a flaky Telegram
-- connection never silently drops an inquiry.
CREATE TABLE outbox (
    id               bigserial PRIMARY KEY,
    channel          text NOT NULL,
    text             text NOT NULL,
    ticket_id        bigint REFERENCES tickets(id) ON DELETE SET NULL,
    status           text NOT NULL DEFAULT 'pending',
    attempts         integer NOT NULL DEFAULT 0,
    next_attempt_at  timestamptz NOT NULL DEFAULT now(),
    last_error       text,
    created_at       timestamptz NOT NULL DEFAULT now(),
    sent_at          timestamptz
);
CREATE INDEX outbox_queue_idx ON outbox (next_attempt_at) WHERE status = 'pending';

CREATE TABLE ai_usage (
    id                 bigserial PRIMARY KEY,
    created_at         timestamptz NOT NULL DEFAULT now(),
    email_id           bigint,
    model              text NOT NULL,
    ok                 boolean NOT NULL,
    prompt_tokens      integer NOT NULL DEFAULT 0,
    completion_tokens  integer NOT NULL DEFAULT 0,
    cache_hit_tokens   integer NOT NULL DEFAULT 0,
    cost               numeric(14, 6) NOT NULL DEFAULT 0,
    latency_ms         integer NOT NULL DEFAULT 0,
    error              text
);
CREATE INDEX ai_usage_created_idx ON ai_usage (created_at);

CREATE TABLE events (
    id       bigserial PRIMARY KEY,
    ts       timestamptz NOT NULL DEFAULT now(),
    level    text NOT NULL,
    source   text NOT NULL,
    message  text NOT NULL,
    detail   text
);
CREATE INDEX events_ts_idx ON events (ts DESC);
CREATE INDEX events_level_idx ON events (level, ts DESC);
