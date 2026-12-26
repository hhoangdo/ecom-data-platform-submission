"""Fill the empty Secret Manager entries with random values.

Terraform creates the entries. This script gives each empty one its first value and skips the others.
A value goes only to gcloud's standard input. It never appears on the screen, in a command, or in a file.
Read a login later with: gcloud secrets versions access latest --secret=ENTRY --project=PROJECT
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import secrets
import shutil
import subprocess


def _random() -> str:
    return secrets.token_hex(24)


def _login_file(user: str, password: str) -> str:
    """Return the salted form that the public login reads."""

    salt = secrets.token_bytes(16)
    return f"{user}:{{SSHA}}{base64.b64encode(hashlib.sha1(password.encode() + salt).digest() + salt).decode()}"


def new_values() -> dict[str, dict[str, str]]:
    chat = {"username": "analyst", "password": _random()}
    return {
        "edai2-platform-postgres": {"username": "postgres", "password": _random(), "database": "postgres"},
        "edai2-platform-postgres-app": {"password": _random()},
        "edai2-platform-valkey": {"password": _random()},
        "edai2-platform-redpanda": {"sasl-user": "edai2", "sasl-password": _random()},
        # OpenSearch refuses a password without upper case and special characters.
        "edai2-platform-opensearch": {"username": "admin", "password": f"Aa1!{_random()}"},
        "edai2-platform-datahub": {"system-update-password": _random()},
        "edai2-platform-grafana": {"admin-user": "admin", "admin-password": _random()},
        "edai2-platform-kagent": {"password": _random()},
        "edai2-platform-agentregistry": {"api-token": _random(), "session-secret": secrets.token_hex(32)},
        "edai2-platform-airflow": {
            "fernet-key": base64.urlsafe_b64encode(secrets.token_bytes(32)).decode(),
            "webserver-secret": _random(), "admin-password": _random(),
        },
        "edai2-ingress-chat-basic-auth": {**chat, "auth": _login_file(chat["username"], chat["password"])},
        "edai2-facade-gateway-entry": {"authorization": _random()},
        "edai2-kagent-gateway-keys": {name: _random() for name in (
            "model-api-key", "support-authorization", "drift-authorization", "coordinator-authorization")},
        "edai2-jenkins-controller": {"admin-user": "admin", "admin-password": _random()},
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--project", required=True)
    project = f"--project={parser.parse_args(argv).project}"
    gcloud = shutil.which("gcloud") or "gcloud"

    def run(*arguments: str, text: str | None = None) -> str:
        done = subprocess.run([gcloud, "secrets", "versions", *arguments, project], input=text, capture_output=True, text=True, timeout=120)
        if done.returncode:
            raise SystemExit(f"gcloud failed for {arguments[1]}: {done.stderr.strip()[-500:]}")
        return done.stdout

    for entry, values in new_values().items():
        if run("list", entry, "--limit=1", "--format=value(name)").strip():
            print(f"{entry}: already has a value")
            continue
        run("add", entry, "--data-file=-", text=json.dumps(values))
        print(f"{entry}: filled")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
