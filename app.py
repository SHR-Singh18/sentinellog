"""Run locally with uvicorn app:app --host 127.0.0.1."""
import hashlib
import json
import sqlite3
from collections import defaultdict, deque
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from routing import Router

ROOT = Path(__file__).resolve().parent
SAMPLE = json.loads((ROOT / 'sample.json').read_text())
WINDOW = timedelta(minutes=5)
LIMIT = 4


class Event(BaseModel):
    model_config = ConfigDict(extra='forbid')
    at: AwareDatetime
    user: str = Field(pattern=r'^[A-Za-z0-9_-]{1,32}$')
    result: Literal['failed', 'success']


class Request(BaseModel):
    title: str = Field(min_length=3, max_length=160, pattern=r'\S')


def alerts(events):
    """Emit once per burst. Success or an expired window re-arms the rule."""
    recent = defaultdict(deque)
    for event in sorted(events, key=lambda e: e.at):
        history = recent[event.user]
        if event.result == 'success':
            history.clear()
            continue
        while history and event.at - history[0] > WINDOW:
            history.popleft()
        history.append(event.at)
        if len(history) == LIMIT:
            yield event.user, event.at


def create_app(database=ROOT / 'queue.sqlite3'):
    app = FastAPI(title="SentinelLog", version="1.0")
    router = Router()

    @contextmanager
    def session():
        db = sqlite3.connect(database, timeout=5)
        db.row_factory = sqlite3.Row
        try:
            with db:
                db.execute("""CREATE TABLE IF NOT EXISTS tickets(
                    id INTEGER PRIMARY KEY, fingerprint TEXT UNIQUE,
                    title TEXT NOT NULL, queue TEXT NOT NULL,
                    state TEXT NOT NULL DEFAULT 'Open')""")
                yield db
        finally:
            db.close()

    def insert(db, title, key=None):
        cursor = db.execute("""INSERT INTO tickets(fingerprint,title,queue) VALUES(?,?,?)
                              ON CONFLICT(fingerprint) DO NOTHING""",
                            (key, title, router.predict(title)))
        return cursor.rowcount

    @app.get("/")
    def home():
        return FileResponse(ROOT / "index.html")

    @app.get("/sample")
    def sample():
        return SAMPLE

    @app.get("/tickets")
    def tickets():
        with session() as db:
            return [dict(r) for r in db.execute("SELECT id,title,queue,state FROM tickets ORDER BY id DESC")]

    @app.post("/tickets", status_code=201)
    def submit(request: Request):
        with session() as db:
            insert(db, request.title.strip())
            return dict(db.execute("SELECT id,title,queue,state FROM tickets WHERE id=last_insert_rowid()").fetchone())

    @app.post("/events")
    def ingest(events: list[Event]):
        if not 1 <= len(events) <= 5000:
            raise HTTPException(422, "Expected 1 to 5000 events")
        created = 0
        with session() as db:
            for user, at in alerts(events):
                key = hashlib.sha256(f"{user}:{int(at.timestamp()*1000000)}".encode()).hexdigest()
                title = f"Repeated failed login attempts for account {user} at {at.isoformat()}"
                created += insert(db, title, key)
        return {"created": created}

    @app.post("/tickets/{ticket_id}/advance")
    def advance(ticket_id: int, state: Literal['Open', 'In review']):
        target = "In review" if state == "Open" else "Resolved"
        with session() as db:
            result = db.execute("UPDATE tickets SET state=? WHERE id=? AND state=?",
                                (target, ticket_id, state))
            if result.rowcount != 1:
                if not db.execute("SELECT 1 FROM tickets WHERE id=?", (ticket_id,)).fetchone():
                    raise HTTPException(404, "Missing ticket")
                raise HTTPException(409, "Status changed. Refresh the queue.")
        return {"state": target}

    return app


app = create_app()
