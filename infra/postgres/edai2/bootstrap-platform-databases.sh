#!/usr/bin/env bash
set -Eeuo pipefail
set +x
umask 077
fail() { printf 'topic24 postgres bootstrap: %s\n' "$1" >&2; exit 1; }
for required_tool in psql od tr mktemp cat rm; do
  command -v "$required_tool" >/dev/null 2>&1 || { printf 'topic24 postgres bootstrap: requires psql, od, tr, mktemp, cat, and rm\n' >&2; exit 2; }
done
readonly pg_admin_user="postgres"
readonly pg_host="127.0.0.1"
readonly pg_port="5432"
readonly migrations_dir="/run/topic24/migrations"
work_dir="$(mktemp -d /tmp/topic24-pg-bootstrap.XXXXXX)" || fail "could not create private workspace"
readonly work_dir
trap 'unset PGPASSWORD admin_password registry_password kagent_password app_password; rm -rf -- "$work_dir"' EXIT

# Every password comes from a mounted Secret file. None is an argument or a log line.
read_password() {
  local file="$1" label="$2" value
  [[ -n "$file" && -r "$file" ]] || fail "$label password file is unavailable"
  value="$(<"$file")"
  [[ -n "$value" ]] || fail "$label password file is empty"
  printf '%s' "$value"
}
admin_password="$(read_password "${POSTGRES_PASSWORD_FILE:-}" "PostgreSQL admin")" || exit 1
registry_password="$(read_password /run/topic24/registry/api-token agentregistry)" || exit 1
kagent_password="$(read_password /run/topic24/kagent/password kagent)" || exit 1
app_password="$(read_password /run/topic24/edai2-app/password edai2_rag)" || exit 1
export PGHOST="$pg_host" PGPORT="$pg_port" PGUSER="$pg_admin_user" PGDATABASE=postgres
unset PGPASSWORD

pg_sql="$work_dir/bootstrap.sql"
pg_output="$work_dir/psql-output"
psql_admin() { PGPASSWORD="$admin_password" psql "$@"; }
psql_app() { PGPASSWORD="$app_password" psql -U edai2_rag -d edai2_rag "$@"; }

ensure_role_database() {
  local role="$1" database="$2" password="$3" password_hex
  local role_state database_state owner_state login_database
  case "$role:$database" in
    agentregistry:agentregistry|kagent:kagent|edai2_rag:edai2_rag) ;;
    *) fail "unsupported database identity" ;;
  esac
  local resource_state
  resource_state="$(psql_admin -XAtq --no-password -F '|' -v ON_ERROR_STOP=1 \
    -c "SELECT EXISTS (SELECT FROM pg_roles WHERE rolname = '$role'), EXISTS (SELECT FROM pg_database WHERE datname = '$database'), COALESCE((SELECT pg_get_userbyid(datdba) = '$role' FROM pg_database WHERE datname = '$database'), true);" \
    2>/dev/null)" || fail "PostgreSQL resource preflight failed for $role"
  IFS='|' read -r role_state database_state owner_state <<< "$resource_state"
  [[ "$owner_state" == "t" ]] || fail "database owner check failed for $database"
  if [[ "$role_state" == "t" ]]; then
    login_database="postgres"
    [[ "$database_state" == "t" ]] && login_database="$database"
    if ! PGPASSWORD="$password" psql -XAtq --no-password -h "$pg_host" -p "$pg_port" \
      -U "$role" -d "$login_database" -v ON_ERROR_STOP=1 \
      -c "SELECT current_user = '$role';" > "$pg_output" 2>/dev/null; then
      fail "existing role password check failed for $role"
    fi
    [[ "$(<"$pg_output")" == "t" ]] || fail "existing role identity check failed for $role"
  fi
  password_hex="$(printf '%s' "$password" | od -An -v -tx1 | tr -d ' \n')"
  [[ -n "$password_hex" && "$password_hex" =~ ^([0-9a-f]{2})+$ ]] || fail "database credential encoding failed"
  cat > "$pg_sql" <<SQL
DO \$topic24\$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '$role') THEN
    EXECUTE format('CREATE ROLE %I LOGIN PASSWORD %L', '$role', convert_from(decode('$password_hex','hex'),'UTF8'));
  END IF;
END
\$topic24\$;
SELECT format('CREATE DATABASE %I OWNER %I', '$database', '$role')
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = '$database')
\gexec
DO \$topic24\$
BEGIN
  IF NOT EXISTS (
    SELECT FROM pg_database
    WHERE datname = '$database' AND pg_get_userbyid(datdba) = '$role'
  ) THEN
    RAISE EXCEPTION 'database owner validation failed';
  END IF;
END
\$topic24\$;
SQL
  if ! psql_admin -Xq --no-password -v ON_ERROR_STOP=1 -f "$pg_sql" > /dev/null 2>/dev/null; then
    fail "role or database creation/ownership check failed for $role"
  fi
  if ! PGPASSWORD="$password" psql -XAtq --no-password -h "$pg_host" -p "$pg_port" -U "$role" -d "$database" -v ON_ERROR_STOP=1 -c "SELECT CASE WHEN current_user = '$role' AND current_database() = '$database' THEN 'ok' ELSE 'invalid' END;" > "$pg_output" 2>/dev/null; then
    fail "password connection check failed for $role"
  fi
  [[ "$(<"$pg_output")" == "ok" ]] || fail "password connection identity check failed for $role"
}

# Run each migration once. Files 002, 003 and 005 cannot run twice, so a table
# records the applied files. The record commits in the same transaction as the file.
apply_migrations() {
  local name applied
  psql_admin -Xq --no-password -d edai2_rag -v ON_ERROR_STOP=1 \
    -c "SET client_min_messages = warning; CREATE EXTENSION IF NOT EXISTS vector;" > /dev/null || fail "vector extension creation failed"
  psql_app -Xq --no-password -v ON_ERROR_STOP=1 \
    -c "SET client_min_messages = warning; CREATE TABLE IF NOT EXISTS edai2_applied_migration (name TEXT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP);" > /dev/null || fail "migration table creation failed"
  for name in 001_extensions.sql 002_knowledge_index.sql 003_section03_features.sql 004_streaming_features.sql 005_operations_rag.sql; do
    [[ -r "$migrations_dir/$name" ]] || fail "migration $name is unavailable"
    applied="$(psql_app -XAtq --no-password -v ON_ERROR_STOP=1 -c "SELECT EXISTS (SELECT FROM edai2_applied_migration WHERE name = '$name');")" || fail "migration lookup failed for $name"
    if [[ "$applied" == "t" ]]; then
      printf 'topic24 postgres bootstrap: migration %s already applied\n' "$name"
      continue
    fi
    psql_app -Xq --no-password -v ON_ERROR_STOP=1 --single-transaction -f "$migrations_dir/$name" \
      -c "INSERT INTO edai2_applied_migration (name) VALUES ('$name');" > /dev/null || fail "migration $name failed"
    printf 'topic24 postgres bootstrap: migration %s applied\n' "$name"
  done
}

ensure_role_database agentregistry agentregistry "$registry_password"
printf 'topic24 postgres bootstrap: agentregistry role/database verified\n'
ensure_role_database kagent kagent "$kagent_password"
printf 'topic24 postgres bootstrap: kagent role/database verified\n'
ensure_role_database edai2_rag edai2_rag "$app_password"
printf 'topic24 postgres bootstrap: edai2_rag role/database verified\n'
apply_migrations
