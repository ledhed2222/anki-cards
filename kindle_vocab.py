#!/usr/bin/env python3
"""
Print new word lookups from a USB-mounted Kindle's Vocabulary Builder as
JSON, for a Claude Code session to turn into cards with the anki-notes skill.
Read-only against the Kindle. Never talks to Anki: the skill writes the
glosses, applies the deck's charter, and its server skips duplicates.

    mise run kindle -- --inspect           # schema + sample rows
    mise run kindle > lookups.json         # lookups since the last sync
    mise run kindle -- --mark-synced <through>

stdout is {"through": <timestamp>, "lookups": [...]}, each lookup keyed by
the `Vocabulario español · Vocab Recognition` field it fills ("Dictionary
form", "Word", "Sentence", "Source"). Once the cards are added, pass
`through` to --mark-synced so the next run starts after it. Lookups without
a sentence, and repeats of a dictionary form within the run, are dropped.

Schema is the community-documented (unofficial) layout of vocab.db:
  WORDS(id, word, stem, lang, category, timestamp, profileid)
  LOOKUPS(id, word_key, book_key, dict_key, pos, usage, timestamp)
  BOOK_INFO(id, asin, guid, lang, title, authors)
Column names can vary by firmware version - run --inspect after a firmware
update.

`lang` on WORDS is per-word (which dictionary Kindle used for that lookup),
not the book's language.
"""

import argparse
import json
import os
import sqlite3
import sys
from typing import cast

_STATE_FILE = os.path.expanduser("~/.anki-cards/kindle_vocab_state.json")


class _Args(argparse.Namespace):
    kindle_path: str = "/Volumes/Kindle"
    lang: str = "es"
    inspect: bool = False
    all: bool = False
    mark_synced: int | None = None


def _load_last_timestamp() -> int:
    if os.path.exists(_STATE_FILE):
        with open(_STATE_FILE, encoding="utf-8") as f:
            return cast(dict[str, int], json.load(f))["last_timestamp"]
    return 0


def _save_last_timestamp(timestamp: int) -> None:
    os.makedirs(os.path.dirname(_STATE_FILE), exist_ok=True)
    with open(_STATE_FILE, "w", encoding="utf-8") as f:
        json.dump({"last_timestamp": timestamp}, f)


def _inspect(conn: sqlite3.Connection) -> None:
    for table in ("WORDS", "LOOKUPS", "BOOK_INFO"):
        print(f"\n=== {table} ===")
        info = cast(list[tuple[object, ...]], conn.execute(f"PRAGMA table_info({table})").fetchall())
        print("columns:", [row[1] for row in info])
        for row in cast(list[tuple[object, ...]], conn.execute(f"SELECT * FROM {table} LIMIT 3").fetchall()):
            print(" ", row)


def _lookups(conn: sqlite3.Connection, lang: str, since: int) -> tuple[int, list[dict[str, str]], int]:
    rows = cast(
        list[tuple[str, str | None, str | None, int, str | None]],
        conn.execute(
            """
            SELECT w.word, w.stem, l.usage, l.timestamp, b.title
            FROM LOOKUPS l
            JOIN WORDS w ON w.id = l.word_key
            LEFT JOIN BOOK_INFO b ON b.id = l.book_key
            WHERE w.lang = ? AND l.timestamp > ?
            ORDER BY l.timestamp ASC
            """,
            (lang, since),
        ).fetchall(),
    )
    through = since
    seen: set[str] = set()
    out: list[dict[str, str]] = []
    for word, stem, usage, timestamp, title in rows:
        through = max(through, timestamp)
        form = stem or word
        if not usage or form.lower() in seen:
            continue
        seen.add(form.lower())
        out.append({
            "Dictionary form": form,
            "Word": word,
            "Sentence": usage.strip(),
            "Source": title or "",
        })
    return through, out, len(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    _ = ap.add_argument("--kindle-path")
    _ = ap.add_argument("--lang")
    _ = ap.add_argument("--inspect", action="store_true", help="print vocab.db schema/sample rows and exit")
    _ = ap.add_argument("--all", action="store_true", help="ignore the last sync and print every lookup")
    _ = ap.add_argument("--mark-synced", type=int, metavar="THROUGH",
                        help="record that lookups up to THROUGH are in Anki, and exit")
    args = ap.parse_args(namespace=_Args())

    if args.mark_synced is not None:
        _save_last_timestamp(args.mark_synced)
        return

    db_path = os.path.join(args.kindle_path, "system", "vocabulary", "vocab.db")
    if not os.path.exists(db_path):
        sys.exit(f"No vocab.db at {db_path} - is the Kindle plugged in and mounted "
                 + f"at {args.kindle_path}? Use --kindle-path to point elsewhere.")
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)

    if args.inspect:
        _inspect(conn)
        return

    since = 0 if args.all else _load_last_timestamp()
    through, lookups, total = _lookups(conn, args.lang, since)
    conn.close()
    json.dump({"through": through, "lookups": lookups}, sys.stdout, ensure_ascii=False, indent=2)
    print(f"{total} {args.lang!r} lookups since {since}, {len(lookups)} printed "
          + "(dropped: no sentence, or a repeat in this run)", file=sys.stderr)


if __name__ == "__main__":
    main()
