# LocalShows

A personal tool for knowing who's coming to town and what they sound like.

It reads upcoming shows from the websites of a few venues in Woodstock and
Saugerties, NY, and will keep a Spotify playlist for each one.

**Status:** listings, Spotify artist matching and song picking work. Playlists and the
daily run come next.

```sh
.venv/bin/localshows dry-run                      # the next 12 months, every venue
.venv/bin/localshows dry-run --venue bearsville   # just one
.venv/bin/localshows match                        # each act's Spotify artist
.venv/bin/localshows songs                        # ...and the songs for each
```

`match` and `songs` need Spotify app keys in a `.env` file at the repo root (gitignored):

```
SPOTIFY_CLIENT_ID=
SPOTIFY_CLIENT_SECRET=
```

It writes its findings to `local/matches.txt`. An act is matched by fuzzy name. When
several Spotify artists share the name, clues tied to each specific artist decide:
first, people or records named in the show's write-up that appear in that artist's
catalog; failing that, being the only one still releasing music. Acts that can't be told apart are left out rather than
guessed; so is a lone match on a one-word name, unless the write-up confirms it.
`config/overrides.json` can pin or skip an act, but is meant to stay empty.

`songs` writes `local/songs.txt`. Each act's songs come only from the Spotify artist it
was matched to: a headliner gets their three most popular tracks and the lead tracks of
their two newest releases from the last three years (openers two and one). Live
versions, remixes and repeats of a song are skipped.

Colony's calendar is drawn by a script, so reading it needs Google Chrome installed.
Titles are turned into headliners and openers by rules and fuzzy matching
(`billing.py`, `fuzzy.py`). There are no hand-kept lists of shows.

## Development

Requires Python 3.12 or newer.

```sh
python3.12 -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/localshows venues
.venv/bin/pytest
.venv/bin/ruff check .
```

## Layout

- `config/venues.json`: the venues and where each one lists its shows
- `state/`: JSON written by the pipeline and committed, so changes have a history
- `src/localshows/`: the code
