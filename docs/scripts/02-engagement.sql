PRAGMA foreign_keys = ON;
BEGIN;
CREATE TABLE account_credentials (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id INTEGER NOT NULL REFERENCES accounts (id) ON DELETE CASCADE,
    credential_type TEXT NOT NULL CHECK (credential_type IN ('cookie', 'token')),
    encrypted_payload TEXT NOT NULL,
    payload_version INTEGER NOT NULL DEFAULT 1,
    last_verified_at TEXT,
    last_verify_result TEXT
        CHECK (last_verify_result IS NULL OR last_verify_result IN
            ('valid', 'invalid', 'verification_required', 'unknown')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (account_id, credential_type)
);

CREATE TABLE account_tags (
    account_id INTEGER NOT NULL REFERENCES accounts (id) ON DELETE CASCADE,
    tag TEXT NOT NULL,
    PRIMARY KEY (account_id, tag)
);

CREATE TABLE accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    platform TEXT NOT NULL,
    platform_account_id TEXT,
    display_name TEXT NOT NULL,
    avatar_url TEXT,
    profile_ref TEXT NOT NULL,
    usage_state TEXT NOT NULL DEFAULT 'enabled'
        CHECK (usage_state IN ('enabled', 'paused')),
    session_state TEXT NOT NULL DEFAULT 'unknown'
        CHECK (session_state IN ('unknown', 'valid', 'invalid', 'verification_required')),
    last_used_at TEXT,
    deleted_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE ai_generations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    platform TEXT NOT NULL,
    target_id INTEGER REFERENCES targets (id) ON DELETE SET NULL,
    intent TEXT NOT NULL,
    tone TEXT,
    model TEXT NOT NULL,
    params_json TEXT NOT NULL,
    candidates_json TEXT NOT NULL,
    adopted_text TEXT,
    duration_ms INTEGER,
    result TEXT NOT NULL CHECK (result IN ('succeeded', 'failed')),
    error_message TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE app_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE batch_control_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id INTEGER REFERENCES task_batches (id) ON DELETE SET NULL,
    task_id INTEGER REFERENCES tasks (id) ON DELETE SET NULL,
    event TEXT NOT NULL CHECK (event IN (
        'paused', 'resumed', 'cancelled', 'takeover_resumed', 'takeover_aborted'
    )),
    actor TEXT NOT NULL DEFAULT 'user',
    detail TEXT,
    occurred_at TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE engagement_context_batches (
 batch_id INTEGER PRIMARY KEY REFERENCES task_batches(id), context_id TEXT NOT NULL,
 revision INTEGER NOT NULL, submission_id TEXT NOT NULL UNIQUE, request_hash TEXT NOT NULL,
 FOREIGN KEY(context_id,revision) REFERENCES engagement_context_revisions(context_id,revision)
);

CREATE TABLE engagement_context_revisions (
 context_id TEXT NOT NULL REFERENCES engagement_contexts(context_id), revision INTEGER NOT NULL,
 snapshot_json TEXT NOT NULL, created_at TEXT NOT NULL, PRIMARY KEY(context_id,revision)
);

CREATE TABLE engagement_contexts (
 context_id TEXT PRIMARY KEY, operation_id TEXT NOT NULL UNIQUE, request_hash TEXT NOT NULL,
 owner_key TEXT NOT NULL, project_id INTEGER, source_json TEXT NOT NULL,
 current_revision INTEGER NOT NULL, created_at TEXT NOT NULL
);

CREATE TABLE "operation_logs" (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    attempt_id TEXT NOT NULL,
    task_id INTEGER REFERENCES tasks (id) ON DELETE SET NULL,
    account_id INTEGER REFERENCES accounts (id) ON DELETE SET NULL,
    account_label TEXT NOT NULL,
    platform TEXT NOT NULL,
    action TEXT NOT NULL CHECK (action IN ('comment','like','share','favorite','follow','repost')),
    occurred_at TEXT NOT NULL,
    result TEXT NOT NULL
        CHECK (result IN ('pending', 'succeeded', 'failed', 'skipped', 'cancelled', 'unknown')),
    duration_ms INTEGER,
    error_code TEXT,
    error_message TEXT,
    diagnostic_ref TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE pending_account_claims (
            profile_ref TEXT PRIMARY KEY,
            platform TEXT NOT NULL
        );

CREATE TABLE schema_migrations (
            version INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            applied_at TEXT NOT NULL
        );

CREATE TABLE targets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    raw_url TEXT NOT NULL,
    normalized_url TEXT NOT NULL,
    platform TEXT NOT NULL,
    content_id TEXT,
    content_type TEXT,
    summary TEXT,
    resolve_state TEXT NOT NULL DEFAULT 'pending'
        CHECK (resolve_state IN ('pending', 'resolved', 'failed')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL, author_id TEXT, author_name TEXT, author_url TEXT,
    UNIQUE (platform, normalized_url)
);

CREATE TABLE task_batches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    target_id INTEGER NOT NULL REFERENCES targets (id) ON DELETE RESTRICT,
    action TEXT NOT NULL CHECK (action IN ('comment','like','share','favorite','follow','repost')),
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'confirmed', 'running', 'completed', 'cancelled')),
    summary_json TEXT,
    created_at TEXT NOT NULL,
    confirmed_at TEXT,
    completed_at TEXT,
    updated_at TEXT NOT NULL
, paused_at TEXT, text_source TEXT NOT NULL DEFAULT 'template');

CREATE TABLE tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id INTEGER NOT NULL REFERENCES task_batches (id) ON DELETE CASCADE,
    account_id INTEGER NOT NULL REFERENCES accounts (id) ON DELETE RESTRICT,
    comment_text TEXT,
    status TEXT NOT NULL DEFAULT 'queued'
        CHECK (status IN ('queued', 'running', 'waiting_for_user', 'succeeded',
            'failed', 'skipped', 'cancelled', 'unknown')),
    attempt_count INTEGER NOT NULL DEFAULT 0,
    started_at TEXT,
    finished_at TEXT,
    error_code TEXT,
    error_message TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL, ai_prompt_version TEXT, ai_model TEXT, ai_generated_at TEXT, ai_edited INTEGER NOT NULL DEFAULT 0,
    UNIQUE (batch_id, account_id)
);

CREATE INDEX account_tags_tag ON account_tags (tag);

CREATE UNIQUE INDEX accounts_platform_identity
    ON accounts (platform, platform_account_id)
    WHERE platform_account_id IS NOT NULL AND deleted_at IS NULL;

CREATE INDEX accounts_platform_usage ON accounts (platform, usage_state, deleted_at);

CREATE UNIQUE INDEX accounts_profile_ref ON accounts (profile_ref);

CREATE INDEX accounts_session_state ON accounts (session_state);

CREATE INDEX ai_generations_created ON ai_generations (created_at);

CREATE INDEX batch_control_events_batch ON batch_control_events (batch_id, id);

CREATE INDEX batch_control_events_time ON batch_control_events (occurred_at);

CREATE INDEX engagement_context_project ON engagement_contexts(project_id,created_at);

CREATE INDEX operation_logs_account_time ON operation_logs (account_id, occurred_at);

CREATE INDEX operation_logs_attempt ON operation_logs (attempt_id, id);

CREATE INDEX operation_logs_filter ON operation_logs (platform, action, result, occurred_at);

CREATE INDEX operation_logs_occurred_at ON operation_logs (occurred_at);

CREATE INDEX task_batches_status ON task_batches (status, created_at);

CREATE INDEX tasks_account ON tasks (account_id, status);

CREATE INDEX tasks_status ON tasks (status, created_at);

CREATE TRIGGER app_settings_rejects_secret_keys_on_insert
BEFORE INSERT ON app_settings
WHEN lower(NEW.key) LIKE '%api_key%'
    OR lower(NEW.key) LIKE '%apikey%'
    OR lower(NEW.key) LIKE '%secret%'
    OR lower(NEW.key) LIKE '%token%'
    OR lower(NEW.key) LIKE '%password%'
    OR lower(NEW.key) LIKE '%cookie%'
BEGIN
    SELECT RAISE(ABORT, 'app_settings_rejects_secret_keys');
END;

CREATE TRIGGER app_settings_rejects_secret_keys_on_update
BEFORE UPDATE ON app_settings
WHEN lower(NEW.key) LIKE '%api_key%'
    OR lower(NEW.key) LIKE '%apikey%'
    OR lower(NEW.key) LIKE '%secret%'
    OR lower(NEW.key) LIKE '%token%'
    OR lower(NEW.key) LIKE '%password%'
    OR lower(NEW.key) LIKE '%cookie%'
BEGIN
    SELECT RAISE(ABORT, 'app_settings_rejects_secret_keys');
END;

CREATE TRIGGER batch_control_events_is_append_only_on_delete
BEFORE DELETE ON batch_control_events
BEGIN
    SELECT RAISE(ABORT, 'batch_control_events_is_append_only');
END;

CREATE TRIGGER batch_control_events_is_append_only_on_update
BEFORE UPDATE ON batch_control_events
BEGIN
    SELECT RAISE(ABORT, 'batch_control_events_is_append_only');
END;

CREATE TRIGGER operation_logs_is_append_only_on_delete
BEFORE DELETE ON operation_logs
BEGIN
    SELECT RAISE(ABORT, 'operation_logs_is_append_only');
END;

CREATE TRIGGER operation_logs_is_append_only_on_update
BEFORE UPDATE ON operation_logs
BEGIN
    SELECT RAISE(ABORT, 'operation_logs_is_append_only');
END;

INSERT INTO schema_migrations (version,name,applied_at) VALUES (1,'initial_local_schema',CURRENT_TIMESTAMP);
INSERT INTO schema_migrations (version,name,applied_at) VALUES (2,'reserve_share_action_for_audit',CURRENT_TIMESTAMP);
INSERT INTO schema_migrations (version,name,applied_at) VALUES (3,'index_global_audit_time',CURRENT_TIMESTAMP);
INSERT INTO schema_migrations (version,name,applied_at) VALUES (4,'batch_pause_and_control_audit',CURRENT_TIMESTAMP);
INSERT INTO schema_migrations (version,name,applied_at) VALUES (5,'ai_generation_provenance',CURRENT_TIMESTAMP);
INSERT INTO schema_migrations (version,name,applied_at) VALUES (6,'per_task_ai_provenance',CURRENT_TIMESTAMP);
INSERT INTO schema_migrations (version,name,applied_at) VALUES (7,'favorite_action',CURRENT_TIMESTAMP);
INSERT INTO schema_migrations (version,name,applied_at) VALUES (8,'target_author_identity',CURRENT_TIMESTAMP);
INSERT INTO schema_migrations (version,name,applied_at) VALUES (9,'recover_cloud_account_claims',CURRENT_TIMESTAMP);
INSERT INTO schema_migrations (version,name,applied_at) VALUES (10,'published_content_context',CURRENT_TIMESTAMP);
COMMIT;
