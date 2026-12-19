"""One transactional snapshot per guest, with an index for customer links."""

from collections import OrderedDict
from collections.abc import Iterator
from contextlib import contextmanager
from secrets import token_urlsafe

import psycopg

import replay_codec


class ReplayDB:
    def __init__(self, dsn: str):
        self.dsn = dsn
        with self.connect() as db:
            db.execute("SELECT pg_advisory_xact_lock(84733207)")
            db.execute("""
                CREATE TABLE IF NOT EXISTS pilo_settings (
                    name text PRIMARY KEY, value text NOT NULL
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS pilo_replays (
                    guest text PRIMARY KEY, version bigint NOT NULL, payload text NOT NULL,
                    changed_at timestamptz NOT NULL DEFAULT now()
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS pilo_links (
                    token text PRIMARY KEY,
                    guest text NOT NULL REFERENCES pilo_replays ON DELETE CASCADE,
                    active boolean NOT NULL
                )
            """)
            db.execute(
                "CREATE INDEX IF NOT EXISTS pilo_links_guest ON pilo_links (guest)"
            )
            db.execute(
                "INSERT INTO pilo_settings VALUES ('session_key', %s) ON CONFLICT DO NOTHING",
                (token_urlsafe(32),),
            )
            row = db.execute(
                "SELECT value FROM pilo_settings WHERE name='session_key'"
            ).fetchone()
            assert row
            self.secret: str = row[0]

    def connect(self) -> psycopg.Connection:
        return psycopg.connect(self.dsn, connect_timeout=5, application_name="pilo")

    def version(self, guest: str, token: str) -> str:
        # The tabs poll frequently. Avoid decoding the whole replay or taking a row lock.
        with self.connect() as db:
            if token == "workspace":
                row = db.execute(
                    "SELECT version FROM pilo_replays WHERE guest=%s", (guest,)
                ).fetchone()
            else:
                row = db.execute(
                    """SELECT version FROM pilo_replays JOIN pilo_links USING (guest)
                       WHERE token=%s AND active""",
                    (token,),
                ).fetchone()
            return str(row[0]) if row else "expired"

    @contextmanager
    def open(self, guest: str, token: str | None) -> Iterator[OrderedDict[str, dict]]:
        """Hold the row until the action, its audit entry and its links commit together."""
        with self.connect() as db:
            if token is not None:
                owner = db.execute(
                    "SELECT guest FROM pilo_links WHERE token=%s", (token,)
                ).fetchone()
                if not owner:
                    yield OrderedDict()
                    return
                guest = owner[0]
            row = db.execute(
                "SELECT payload FROM pilo_replays WHERE guest=%s FOR UPDATE", (guest,)
            ).fetchone()
            states: OrderedDict[str, dict] = OrderedDict()
            if row:
                states[guest] = replay_codec.loads(row[0])
            yield states
            if row and guest not in states:
                db.execute("DELETE FROM pilo_replays WHERE guest=%s", (guest,))
            for key, state in states.items():
                payload = replay_codec.dumps(state)
                if row and payload == row[0]:
                    continue
                if row:
                    db.execute(
                        """UPDATE pilo_replays SET payload=%s, version=%s, changed_at=now()
                           WHERE guest=%s""",
                        (payload, state["version"], key),
                    )
                    db.execute("DELETE FROM pilo_links WHERE guest=%s", (key,))
                else:
                    db.execute(
                        "INSERT INTO pilo_replays (guest, version, payload) VALUES (%s, %s, %s)",
                        (key, state["version"], payload),
                    )
                # Keep expired tokens addressable for renewal. The route rechecks scope.
                links = [
                    (link["token"], key, state["now"] < link["expires"])
                    for link in state["links"].values()
                ]
                links.extend(
                    (item["link"]["token"], key, False)
                    for item in state.get("booking_requests", {}).values()
                    if item.get("link")
                )
                if links:
                    with db.cursor() as cursor:
                        cursor.executemany(
                            "INSERT INTO pilo_links VALUES (%s, %s, %s)", links
                        )
