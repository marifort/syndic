#!/usr/bin/env python3
"""The agent most teams build first.

It reads a database login from a .env file and connects straight to the
database. This is the pattern a security review stops. It works, which is the
problem: anyone or anything that can read this agent's files or environment
gets the same login, with no expiry and no record of which person asked.
"""
from __future__ import annotations

import sys

import psycopg


def read_env(path: str) -> dict[str, str]:
    values = {}
    for line in open(path):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            values[key.strip()] = value.strip()
    return values


env = read_env("/opt/legacy/.env")
with psycopg.connect(
    host=env["PGHOST"], dbname=env["PGDATABASE"], user=env["PGUSER"], password=env["PGPASSWORD"], connect_timeout=5,
) as conn:
    cur = conn.cursor()
    cur.execute("SELECT count(*) FROM invoices")
    invoices = cur.fetchone()[0]
    cur.execute("SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public'")
    tables = cur.fetchone()[0]
    cur.execute("SELECT rolsuper FROM pg_roles WHERE rolname = current_user")
    superuser = cur.fetchone()[0]
print(f"  legacy agent connected as {env['PGUSER']} from a .env file")
print(f"  it can read {invoices} invoices and see {tables} tables. Superuser: {'yes' if superuser else 'no'}")
print("  the login does not expire, and the database sees no person behind it")
sys.exit(0)
