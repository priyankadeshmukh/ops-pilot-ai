"""Private SQLite checkpoints and single-use pause claims for LangGraph."""

import os
import secrets
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from langgraph.checkpoint.sqlite import SqliteSaver

from src.escalation import Decision, Ticket, canonical
from src.knowledge_index import DEFAULT_STORE


@contextmanager
def checkpoint_store(directory: Path) -> Iterator[SqliteSaver]:
    """Open one synchronous saver in private host storage.

    Args:
        directory: Host-owned private index directory, or an isolated test directory.

    Yields:
        A saver shared with LangGraph's checkpoint writer until invocation ends.

    Raises:
        OSError: If the restricted file cannot be opened.
        sqlite3.Error: If storage is unavailable, locked or damaged.
    """
    # Keep default checkpoints outside the entire disposable index tree.
    # Custom hosts and test fixtures explicitly own their storage directory.
    if directory.resolve() == DEFAULT_STORE.resolve():
        directory = DEFAULT_STORE.parent / "week3"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = directory / "investigations.sqlite"
    os.close(os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600))
    with closing(sqlite3.connect(path, timeout=2, check_same_thread=False)) as conn:
        saver = SqliteSaver(conn)
        saver.setup()
        with conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS clarification_claims (
                thread TEXT PRIMARY KEY, checkpoint TEXT NOT NULL, digest BLOB NOT NULL
            )""")
            conn.execute("""CREATE TABLE IF NOT EXISTS simulated_tickets (
                thread TEXT PRIMARY KEY, ticket_id TEXT UNIQUE NOT NULL,
                payload TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )""")
            conn.execute("""CREATE TABLE IF NOT EXISTS escalation_history (
                thread TEXT PRIMARY KEY, checkpoint TEXT NOT NULL, payload_digest TEXT NOT NULL,
                decision TEXT NOT NULL CHECK(decision IN ('approve','reject')),
                outcome TEXT NOT NULL, ticket_id TEXT, decided_at TEXT DEFAULT CURRENT_TIMESTAMP
            )""")
        yield saver


def _digest(token: str, thread: str, checkpoint: str, payload: str | None) -> bytes:
    """Keep existing clarification claims compatible and domain-separate ticket review."""
    if payload is None:
        return sha256(token.encode()).digest()
    return sha256(f"review:{thread}:{checkpoint}:{token}:{payload}".encode()).digest()


def issue_claim(saver: SqliteSaver, thread: str, checkpoint: str,
                ticket: Ticket | None = None) -> str:
    """Issue a fresh capability only after a graph pause is durable.

    Args:
        saver: Current thread's SQLite saver.
        thread: Random investigation identifier.
        checkpoint: Exact paused checkpoint identifier.
        ticket: Canonical approval scope, absent for clarification.

    Returns:
        Single-use secret for the caller. Only its digest reaches SQLite.

    Raises:
        sqlite3.Error: If the claim cannot be persisted.
    """
    token = secrets.token_hex(32)
    payload = canonical(ticket) if ticket is not None else None
    with saver.conn:
        saver.conn.execute("INSERT INTO clarification_claims VALUES (?, ?, ?)",
                           (thread, checkpoint, _digest(token, thread, checkpoint, payload)))
    return token


def consume_claim(saver: SqliteSaver, thread: str, checkpoint: str, token: str) -> bool:
    """Atomically claim a paused thread before performing any new work.

    Args:
        saver: Current SQLite saver.
        thread: Investigation being resumed.
        checkpoint: Latest persisted checkpoint for this thread.
        token: Caller-held capability, never part of the graph state.

    Returns:
        True only for the first matching claimant. A crash after this commit
        deliberately prevents automatic replay of potentially billable work.

    Raises:
        sqlite3.Error: If the transaction cannot be committed.
    """
    with saver.conn:
        return _consume(saver.conn, thread, checkpoint, token, None)


def _consume(conn: sqlite3.Connection, thread: str, checkpoint: str, token: str,
             payload: str | None) -> bool:
    """Delete a matching capability inside the caller's transaction."""
    cursor = conn.execute(
        "DELETE FROM clarification_claims WHERE thread=? AND checkpoint=? AND digest=?",
        (thread, checkpoint, _digest(token, thread, checkpoint, payload)))
    return cursor.rowcount == 1


def record_review(saver: SqliteSaver, thread: str, checkpoint: str, token: str,
                  ticket: Ticket, decision: Decision) -> dict | None:
    """Atomically consume a review claim and record its sole local outcome.

    Args:
        saver: Private database for the paused graph.
        thread: Investigation owning the proposal.
        checkpoint: Latest approval interrupt.
        token: One-time host capability.
        ticket: Original proposal revalidated against the reviewed payload.
        decision: Explicit human choice submitted by the host.

    Returns:
        Content-free receipt or None on replay or scope mismatch.

    Raises:
        sqlite3.Error: If the decision cannot be durably recorded. The outer
            transaction rolls back, including any provisional ticket row.
    """
    if decision not in ("approve", "reject") or ticket["investigation_id"] != thread:
        return None
    payload = canonical(ticket)
    conn = saver.conn
    with conn:
        if not _consume(conn, thread, checkpoint, token, payload):
            return None
        ticket_id = None
        if decision == "reject":
            outcome = "escalation_rejected"
            events = ["rejected"]
        else:
            # Preserve the approval and a failure event if the ticket insert
            # alone fails. A unique thread key also prevents duplicate tickets.
            events = ["approved"]
            conn.execute("SAVEPOINT create_ticket")
            try:
                ticket_id = "SIM-" + uuid4().hex
                conn.execute("INSERT INTO simulated_tickets(thread,ticket_id,payload) VALUES (?,?,?)",
                             (thread, ticket_id, payload))
                outcome = "ticket_created"
            except sqlite3.Error:
                conn.execute("ROLLBACK TO create_ticket")
                ticket_id = None
                outcome = "ticket_creation_failed"
            conn.execute("RELEASE create_ticket")
            events.append(outcome)
        conn.execute("""INSERT INTO escalation_history
            (thread,checkpoint,payload_digest,decision,outcome,ticket_id) VALUES (?,?,?,?,?,?)""",
                     (thread, checkpoint, sha256(payload.encode()).hexdigest(),
                      decision, outcome, ticket_id))
    return {"ticket_id": ticket_id, "events": events, "outcome": outcome}
