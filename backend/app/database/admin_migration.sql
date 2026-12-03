-- Account authentication and administration (safe to re-run).
ALTER TABLE users ADD COLUMN IF NOT EXISTS email VARCHAR(254);
ALTER TABLE users ADD COLUMN IF NOT EXISTS full_name VARCHAR(200);
ALTER TABLE users ADD COLUMN IF NOT EXISTS password_hash TEXT;
CREATE UNIQUE INDEX IF NOT EXISTS uq_users_email ON users(lower(email));
CREATE UNIQUE INDEX IF NOT EXISTS uq_single_admin ON users(role) WHERE role = 'admin';
CREATE TABLE IF NOT EXISTS auth_sessions (
    token_hash CHAR(64) PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_auth_sessions_user ON auth_sessions(user_id);

-- Reserve the single administrator account; seed_admin sets its password locally.
INSERT INTO users (email, full_name, role, status)
VALUES ('admin@example.com', 'Administrator', 'admin', 'ACTIVE')
ON CONFLICT DO NOTHING;
