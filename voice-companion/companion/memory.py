"""Private, encrypted-at-rest memory.

Everything the companion remembers lives in one SQLite file on your disk:
  * the folder is created 0700 and the file 0600 (owner-only);
  * every message and fact is encrypted with Fernet (AES-128-CBC + HMAC-SHA256)
    using a key derived from your passphrase with scrypt; the passphrase and
    key are never written to disk;
  * SQLite `secure_delete` is on, so forgotten data is overwritten, not just
    unlinked from the index.

Only row ids, timestamps, the speaker role ("user"/"assistant") and which
character a turn belongs to are stored in the clear.
"""
from __future__ import annotations

import base64
import os
import re
import sqlite3
import stat
import time
from dataclasses import dataclass
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

_SCRYPT_N = 2**15
_CHECK_PLAINTEXT = b"caremella-memory-v1"
_WORD = re.compile(r"[a-z0-9']+")
_STOPWORDS = frozenset(
    "a an and are as at be but by do for from has have i i'm in is it its me my "
    "of on or so that the this to was we what when where who why will with you your".split()
)


class WrongPassphraseError(Exception):
    pass


@dataclass(frozen=True)
class Fact:
    id: int
    ts: float
    text: str


@dataclass(frozen=True)
class Turn:
    id: int
    ts: float
    role: str
    text: str
    character: str = ""


def _derive_key(passphrase: str, salt: bytes) -> bytes:
    kdf = Scrypt(salt=salt, length=32, n=_SCRYPT_N, r=8, p=1)
    return base64.urlsafe_b64encode(kdf.derive(passphrase.encode("utf-8")))


def _words(text: str) -> set[str]:
    return {w for w in _WORD.findall(text.lower()) if w not in _STOPWORDS and len(w) > 1}


class MemoryStore:
    def __init__(self, path: str | Path, passphrase: str):
        if not passphrase:
            raise ValueError("A passphrase is required to open the memory store.")
        self.path = Path(path).expanduser()
        self._prepare_location()
        self._db = sqlite3.connect(self.path)
        os.chmod(self.path, stat.S_IRUSR | stat.S_IWUSR)
        self._db.execute("PRAGMA secure_delete = ON")
        self._db.execute("PRAGMA journal_mode = DELETE")
        self._db.executescript(
            """
            CREATE TABLE IF NOT EXISTS meta  (key TEXT PRIMARY KEY, value BLOB NOT NULL);
            CREATE TABLE IF NOT EXISTS turns (id INTEGER PRIMARY KEY, ts REAL NOT NULL,
                                              role TEXT NOT NULL, content BLOB NOT NULL);
            CREATE TABLE IF NOT EXISTS facts (id INTEGER PRIMARY KEY, ts REAL NOT NULL,
                                              content BLOB NOT NULL);
            """
        )
        cols = {r[1] for r in self._db.execute("PRAGMA table_info(turns)")}
        if "character" not in cols:  # upgrade a v0.1 database in place
            self._db.execute("ALTER TABLE turns ADD COLUMN character TEXT NOT NULL DEFAULT ''")
        self._fernet = self._unlock(passphrase)

    # -- setup -------------------------------------------------------------
    def _prepare_location(self) -> None:
        old = os.umask(0o077)
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if not self.path.exists():
                self.path.touch(mode=0o600)
        finally:
            os.umask(old)
        try:
            os.chmod(self.path.parent, stat.S_IRWXU)
        except PermissionError:
            pass  # folder owned by someone else (e.g. a shared parent); file is still 0600

    def _meta(self, key: str) -> bytes | None:
        row = self._db.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return row[0] if row else None

    def _unlock(self, passphrase: str) -> Fernet:
        salt = self._meta("salt")
        if salt is None:
            salt = os.urandom(16)
            f = Fernet(_derive_key(passphrase, salt))
            with self._db:
                self._db.execute("INSERT INTO meta VALUES ('salt', ?)", (salt,))
                self._db.execute("INSERT INTO meta VALUES ('check', ?)", (f.encrypt(_CHECK_PLAINTEXT),))
            return f
        f = Fernet(_derive_key(passphrase, salt))
        try:
            if f.decrypt(self._meta("check")) != _CHECK_PLAINTEXT:
                raise InvalidToken
        except InvalidToken:
            self._db.close()
            raise WrongPassphraseError("Wrong passphrase for the memory store.") from None
        return f

    def _enc(self, text: str) -> bytes:
        return self._fernet.encrypt(text.encode("utf-8"))

    def _dec(self, blob: bytes) -> str:
        return self._fernet.decrypt(blob).decode("utf-8")

    # -- encrypted key/value state (mood, summaries) ------------------------
    def set_secret(self, key: str, text: str) -> None:
        with self._db:
            self._db.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", ("s:" + key, self._enc(text)))

    def get_secret(self, key: str) -> str | None:
        blob = self._meta("s:" + key)
        return self._dec(blob) if blob is not None else None

    # -- conversation turns (kept separately per character) -----------------
    def add_turn(self, role: str, text: str, character: str = "") -> int:
        if role not in ("user", "assistant"):
            raise ValueError(f"bad role {role!r}")
        with self._db:
            cur = self._db.execute(
                "INSERT INTO turns (ts, role, content, character) VALUES (?, ?, ?, ?)",
                (time.time(), role, self._enc(text), character),
            )
        return cur.lastrowid

    def _rows_to_turns(self, rows) -> list[Turn]:
        return [Turn(i, ts, role, self._dec(c), ch) for i, ts, role, c, ch in rows]

    def recent_turns(self, n: int, character: str = "") -> list[Turn]:
        rows = self._db.execute(
            "SELECT id, ts, role, content, character FROM turns WHERE character = ? ORDER BY id DESC LIMIT ?",
            (character, n),
        ).fetchall()
        return self._rows_to_turns(reversed(rows))

    def turns_after(self, after_id: int, character: str = "") -> list[Turn]:
        rows = self._db.execute(
            "SELECT id, ts, role, content, character FROM turns WHERE character = ? AND id > ? ORDER BY id",
            (character, after_id),
        ).fetchall()
        return self._rows_to_turns(rows)

    # -- facts ---------------------------------------------------------------
    def add_fact(self, text: str) -> int:
        with self._db:
            cur = self._db.execute("INSERT INTO facts (ts, content) VALUES (?, ?)", (time.time(), self._enc(text)))
        return cur.lastrowid

    def facts(self) -> list[Fact]:
        rows = self._db.execute("SELECT id, ts, content FROM facts ORDER BY id").fetchall()
        return [Fact(i, ts, self._dec(c)) for i, ts, c in rows]

    def relevant_facts(self, query: str, k: int) -> list[Fact]:
        """Facts sharing the most words with `query`; newest facts break ties.

        Decryption happens in memory, so ranking works without storing any
        searchable plaintext index on disk.
        """
        q = _words(query)
        scored = [(len(q & _words(f.text)), f.id, f) for f in self.facts()]
        scored.sort(key=lambda t: (t[0], t[1]), reverse=True)
        hits = [f for score, _, f in scored if score > 0][:k]
        if len(hits) < k:  # top up with the newest facts for general context
            for _, _, f in scored:
                if f not in hits:
                    hits.append(f)
                if len(hits) >= k:
                    break
        return hits

    def delete_fact(self, fact_id: int) -> bool:
        with self._db:
            cur = self._db.execute("DELETE FROM facts WHERE id = ?", (fact_id,))
        return cur.rowcount > 0

    # -- wiping --------------------------------------------------------------
    def forget_conversations(self, character: str | None = None) -> None:
        """Erase conversation history (one character's, or everyone's) and the summaries/moods with it."""
        with self._db:
            if character is None:
                self._db.execute("DELETE FROM turns")
                self._db.execute("DELETE FROM meta WHERE key LIKE 's:%'")
            else:
                self._db.execute("DELETE FROM turns WHERE character = ?", (character,))
                self._db.execute("DELETE FROM meta WHERE key LIKE ?", (f"s:%:{character}",))
        self._db.execute("VACUUM")

    def forget_all(self) -> None:
        with self._db:
            self._db.execute("DELETE FROM turns")
            self._db.execute("DELETE FROM facts")
            self._db.execute("DELETE FROM meta WHERE key LIKE 's:%'")
        self._db.execute("VACUUM")

    def close(self) -> None:
        self._db.close()
