# SIGNARY — PostgreSQL Provisioning Guide (Mission 01.2 Reconciled)

**Target Engine:** PostgreSQL 16+ / 18 (`postgresql-x64-18` observed `Running` on `127.0.0.1:5432`)  
**Migration Schema:** [`backend/migrations/001_identity_schema.sql`](../../backend/migrations/001_identity_schema.sql)  
**Environment Template:** [`backend/.env.example`](../../backend/.env.example)  
**Gitignore Rule:** [`.gitignore`](../../.gitignore) lines 17–19 (`backend/.env` is ignored; never commit credentials)

---

## 1. Prerequisites & Governance Rules

1. PostgreSQL service `postgresql-x64-18` must be running and reachable at `127.0.0.1:5432`.
2. **Client Availability:** No `psql.exe` client binary resides on `K:`. An authorized database administrator must execute all privileged DDL steps from their sanctioned administrator `psql` / pgAdmin session using the `postgres` superuser (or an equivalent role holding `CREATEROLE` and `CREATEDB`).
3. **Zero Credential Assumptions:**
   - Never assume an existing `signary` role already has a known password.
   - Never log, echo, or commit passwords or full DSNs into terminal history, CI logs, or Git-tracked files.
   - Never drop, recreate, or overwrite an existing `signary` or `signary_test` database automatically. If an existing database has unexpected ownership or encoding, stop and report it to the database administrator before proceeding.
4. **No Extensions Required:** [`backend/migrations/001_identity_schema.sql`](../../backend/migrations/001_identity_schema.sql) generates UUIDs in Python (`uuid.uuid4()`) and enforces case-insensitive email uniqueness via `UNIQUE INDEX idx_users_email_lower ON users (LOWER(email))`. Do **not** install `uuid-ossp`, `pgcrypto`, or `citext`.

---

## 2. Step A — Inspect Existing State & Provision Role Safely

Connect via an administrator `psql` session to the maintenance database (`postgres`), **never inside an explicit `BEGIN` transaction block** (required because Step B uses `CREATE DATABASE`):

```sql
-- 1. Inspect existing role and databases BEFORE modifying anything
SELECT rolname, rolsuper, rolcreatedb, rolcreaterole, rolcanlogin, rolconnlimit
FROM pg_roles
WHERE rolname = 'signary';

SELECT d.datname,
       pg_get_userbyid(d.datdba) AS owner,
       pg_encoding_to_char(d.encoding) AS encoding,
       d.datcollate,
       d.datctype
FROM pg_database d
WHERE d.datname IN ('signary', 'signary_test')
ORDER BY d.datname;
```

- **Stop Check:** If `signary` or `signary_test` already exists in the query above with an `owner` other than `signary` or an encoding other than `UTF8`, **STOP and reconcile with the administrator** before running any creation/privilege statement.

Create or normalize the dedicated `signary` role idempotently **without placing any password literal in SQL scripts or shell history**:

```sql
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'signary') THEN
        CREATE ROLE signary WITH
            LOGIN
            NOSUPERUSER
            NOCREATEDB
            NOCREATEROLE
            NOINHERIT
            NOREPLICATION
            CONNECTION LIMIT 32;
    ELSE
        ALTER ROLE signary WITH
            LOGIN
            NOSUPERUSER
            NOCREATEDB
            NOCREATEROLE
            NOINHERIT
            NOREPLICATION
            CONNECTION LIMIT 32;
    END IF;
END
$$;
```

Set or rotate the `signary` role password interactively inside `psql` so the password is read with echo disabled (`\password`), never printed in logs or history:

```sql
\password signary
```

*(Enter and confirm a fresh 32+ character random password when prompted.)*

---

## 3. Step B — Idempotent Database Creation (`CREATE DATABASE` Outside Transactions)

PostgreSQL rejects `CREATE DATABASE` inside any `DO $$ ... $$` block or explicit `BEGIN ... COMMIT` transaction (`ERROR: CREATE DATABASE cannot run inside a transaction block`). Using `psql`'s `\gexec` meta-command evaluates the `SELECT` first and only executes `CREATE DATABASE` at top level when missing, making reruns completely safe without dropping or overwriting existing databases:

```sql
SELECT format(
    'CREATE DATABASE %I WITH OWNER = signary ENCODING = ''UTF8'' TEMPLATE = template0',
    'signary'
)
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'signary')\gexec

SELECT format(
    'CREATE DATABASE %I WITH OWNER = signary ENCODING = ''UTF8'' TEMPLATE = template0',
    'signary_test'
)
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'signary_test')\gexec

REVOKE ALL ON DATABASE signary FROM PUBLIC;
REVOKE ALL ON DATABASE signary_test FROM PUBLIC;
GRANT CONNECT ON DATABASE signary TO signary;
GRANT CONNECT ON DATABASE signary_test TO signary;
```

---

## 4. Step C — Least-Privilege Schema & Table Privileges

Run the following block inside **`\c signary`**, and then switch to **`\c signary_test`** and repeat identically:

```sql
-- Verify expected owner before tightening schema privileges
SELECT current_database() AS db, pg_get_userbyid(datdba) AS owner
FROM pg_database
WHERE datname = current_database();

-- Revoke broad PUBLIC rights on public schema (PostgreSQL 15+ hardened baseline)
REVOKE ALL ON SCHEMA public FROM PUBLIC;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;

-- Allow signary only inside public schema of its own databases
GRANT USAGE, CREATE ON SCHEMA public TO signary;

-- Least-privilege defaults for tables & sequences created by migrations
ALTER DEFAULT PRIVILEGES FOR ROLE signary IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO signary;

ALTER DEFAULT PRIVILEGES FOR ROLE signary IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO signary;
```

### Verification Without Exposing Credentials
From the administrator session (no passwords queried or printed):

```sql
SELECT
    current_database() AS db,
    has_database_privilege('signary', current_database(), 'CONNECT') AS can_connect,
    has_schema_privilege('signary', 'public', 'USAGE') AS can_use_public,
    has_schema_privilege('signary', 'public', 'CREATE') AS can_create_objects,
    (SELECT rolsuper FROM pg_roles WHERE rolname = 'signary') AS is_superuser;
```

Expected output for **both** `signary` and `signary_test`: `can_connect = t`, `can_use_public = t`, `can_create_objects = t`, `is_superuser = f`.

Then test direct role login via `psql` interactive password prompt (`-W` prompts cleanly without passing secrets in CLI arguments):

```powershell
psql -h 127.0.0.1 -p 5432 -U signary -d signary -W -c "SELECT current_user, current_database();"
psql -h 127.0.0.1 -p 5432 -U signary -d signary_test -W -c "SELECT current_user, current_database();"
```

---

## 5. Step D — Migration Execution & Connection Pooling

### Schema Migration Required by `001_identity_schema.sql`
`001_identity_schema.sql` creates:
- `schema_migrations` (`PRIMARY KEY (version)`)
- `users` (`PRIMARY KEY (id)` + functional unique index `idx_users_email_lower`)
- `auth_sessions` (`PRIMARY KEY (id)` + `REFERENCES users(id) ON DELETE CASCADE` + 3 indexes)
- `email_verification_tokens` (`PRIMARY KEY (id)` + `REFERENCES users(id) ON DELETE CASCADE` + index)
- `password_reset_tokens` (`PRIMARY KEY (id)` + `REFERENCES users(id) ON DELETE CASCADE` + index)
- `auth_rate_limits` (`PRIMARY KEY (bucket_key)`)

Once `K:`-resident Python is approved/prepared and `SIGNARY_DATABASE_URL` is configured in `backend/.env`, `PostgresIdentityStore.ensure_migrated()` ([`backend/app/auth/store.py`](../../backend/app/auth/store.py)) executes `backend/migrations/*.sql` idempotently inside a single database transaction on application startup and tracks versions in `schema_migrations`.

### Connection Pooling (`PostgresIdentityStore`)
- Backed by `psycopg[binary]>=3.2,<4` (`dict_row`, `connect_timeout=5`).
- Bounded thread-safe LIFO queue (`max_pool_size=8` per Uvicorn worker) with clean `rollback()` on exceptions and `store.close()` in FastAPI `lifespan` teardown ([`backend/app/main.py`](../../backend/app/main.py)).

---

## 6. Connection Strings & `backend/.env` Setup

1. Store secrets **strictly** in gitignored [`backend/.env`](../../backend/.env) (never in `.env.example`, docs, or Git-tracked files).
2. **URL-encoding rule:** Reserved URI characters in passwords **must** be percent-encoded per RFC 3986 (otherwise `psycopg` / URI parsers misread host or port boundaries):
   - `@` -> `%40`, `:` -> `%3A`, `/` -> `%2F`, `#` -> `%23`, `?` -> `%3F`, `%` -> `%25`, `+` -> `%2B`, `&` -> `%26`.
   - Tip: Prefer generating passwords from URL-safe base64url / alphanumeric characters (`[A-Za-z0-9_-]`), or percent-encode with Python `urllib.parse.quote(password, safe="")`.
3. Keep application and test DSNs strictly separated (`signary` vs `signary_test`):

```env
# backend/.env (gitignored — local development / runtime)
SIGNARY_DATABASE_URL=postgresql://signary:<URL_ENCODED_PASSWORD>@127.0.0.1:5432/signary
SIGNARY_AUTH_JWT_SECRET=<AT_LEAST_32_BYTE_RANDOM_SECRET>
SIGNARY_AUTH_ACCESS_TTL_SECONDS=900
SIGNARY_AUTH_REFRESH_TTL_SECONDS=2592000
SIGNARY_EMAIL_PROVIDER=none
```

```powershell
# Separate test-session environment variable for isolated live PostgreSQL tests
$env:SIGNARY_TEST_DATABASE_URL = "postgresql://signary:<URL_ENCODED_PASSWORD>@127.0.0.1:5432/signary_test"
```
