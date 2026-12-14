"""Read a lab-only Lakebase table with short-lived CLI credentials. No secrets on disk."""

import json
import os
import subprocess

from .discovery import namespace


def cli(*args):
    cmd = ["databricks", *args, "-o", "json"]
    return json.loads(
        subprocess.run(
            cmd, capture_output=True, check=True, text=True, timeout=60
        ).stdout
    )


def connect():
    import psycopg

    endpoint = f"projects/{os.environ['LAKEBASE_PROJECT']}/branches/production/endpoints/primary"
    host = cli("postgres", "get-endpoint", endpoint)["status"]["hosts"]["host"]
    user = cli("current-user", "me")["userName"]
    token = cli("postgres", "generate-database-credential", endpoint)["token"]
    return psycopg.connect(
        host=host,
        dbname=namespace().split(".")[0],
        user=user,
        password=token,
        connect_timeout=12,
        sslmode="verify-full",
        sslrootcert=os.getenv("PGSSLROOTCERT", "system"),
        autocommit=True,
    )


def rows(conn, revision, profile=None):
    schema = namespace().split(".")[1]
    extra = " AND shopper=%s" if profile else ""
    return conn.execute(
        f"""SELECT shopper,candidate,revision,eligible,score FROM {schema}.features_online
      WHERE revision=%s{extra} ORDER BY shopper,candidate""",
        (revision, profile) if profile else (revision,),
    ).fetchall()


if __name__ == "__main__":
    with connect() as conn:
        print("rows", len(rows(conn, 1)))
