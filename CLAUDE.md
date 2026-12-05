# kindle_x_anki

Read-only Kindle extractors (`kindle_vocab.py`, `reading_stats.py`) whose
output a Claude Code session acts on. See `README.md`.

- Never write to the Kindle. Open `vocab.db` with `?mode=ro`.
- Neither script talks to Anki or Google. Cards go through the anki-notes
  plugin's skill; the reading sheet goes through the Sheets connector.
- `kindle_vocab.py`'s output keys are the field names of
  `Vocabulario español · Vocab Recognition`. If that note type's fields
  change, change the keys to match.
- Every script is a mise task in `mise.toml`; `mise run typecheck` is the CI
  check.
