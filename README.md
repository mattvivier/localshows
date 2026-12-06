# LocalShows

A personal tool for knowing who's coming to town and what they sound like.

Every night it reads the upcoming shows at venues in Woodstock, Saugerties and Kingston,
NY, works out who's playing, and keeps one public Spotify playlist per venue: each act's
songs, in show order, the headliner before the openers. [VENUES.md](VENUES.md) lists
every venue considered and why it is or isn't read.

## How it works

1. **Listings.** Each venue's own website (or the ticketing page it uses) is read
   politely: robots.txt is honored and nothing is worked around. Colony's page is drawn
   by a script, so it's read with a headless Chrome. Nothing is entered by hand.
2. **Who's playing.** Titles are turned into headliners and openers by general rules
   and fuzzy matching (`billing.py`, `fuzzy.py`). Open mics, trivia, films, readings,
   workshops and the like are skipped.
3. **Spotify artist.** Found by fuzzy name. When several artists share the name, the one
   whose catalog has people or records named in the show's write-up wins. Acts that
   can't be told apart are left out rather than guessed, and so is a lone match on a
   one-word name unless the write-up confirms it.
4. **Songs.** Only from that one Spotify artist: a headliner's three most popular tracks
   plus the lead tracks of their two newest releases from the last three years
   (openers: two and one). No live versions, remixes or repeats.
5. **Playlists.** Fully replaced each night. If a venue would lose more than 30% of its
   upcoming songs (not counting shows that simply passed) or go empty, the change is held
   and an issue opens; add the `approved` label to let it through.

Alerts are GitHub issues labeled `localshows`:

- **Can't read <venue>**: its playlist keeps the last good listings; closes by itself
  once the site reads again.
- **Hold: <venue> playlist change**: see step 5.
- **Finish setup / Spotify login expires soon**: the Spotify login lasts six months.

The nightly run is [.github/workflows/nightly.yml](.github/workflows/nightly.yml) (4:30am
Eastern). It commits `state/`, which holds only IDs and dates: each venue's last good
listings, act-to-artist matches and song picks (both rechecked weekly), and playlist IDs.

## Setup

Requires Python 3.12 or newer and Google Chrome.

```sh
python3.12 -m venv .venv
.venv/bin/pip install -e '.[dev]'
```

A Spotify app (developer.spotify.com, with the redirect URI
`http://127.0.0.1:8888/callback`) supplies keys for a `.env` file at the repo root,
which is gitignored:

```
SPOTIFY_CLIENT_ID=
SPOTIFY_CLIENT_SECRET=
```

Then, once (and again every six months):

```sh
.venv/bin/localshows login     # opens Spotify in the browser; saves the login to .env
gh secret set -f .env          # gives the nightly run the same keys
git add state/auth.json && git commit -m "Spotify login" && git push
```

## Commands

```sh
.venv/bin/localshows dry-run    # the next 12 months of shows; never touches Spotify
.venv/bin/localshows match      # each act's Spotify artist, to local/matches.txt
.venv/bin/localshows songs      # ...and the songs, to local/songs.txt
.venv/bin/localshows run        # the nightly run
```

Each takes `--venue ID` (repeatable) to limit it to some venues.
`config/overrides.json` can pin or skip an act's artist, but is meant to stay empty.

## Development

```sh
.venv/bin/pytest
.venv/bin/ruff check . && .venv/bin/ruff format --check .
```

- `config/venues.json`: the venues and where each one lists its shows
- `src/localshows/readers/`: one reader per kind of venue page
- `state/`: JSON written by the nightly run and committed
