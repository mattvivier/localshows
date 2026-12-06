"""The nightly run: listings -> artists -> songs -> one playlist per venue, plus alerts.

State kept in the repo (IDs and dates only, never Spotify's names or metadata):
  shows.json      each venue's last good listings, used when its site can't be read
  matches.json    act -> Spotify artist ID (or none), rechecked weekly
  songs.json      artist -> picked track IDs, rechecked weekly
  playlists.json  venue -> playlist ID and its current tracks with their show dates
  auth.json       when the Spotify login was made (it lasts six months)
"""

import dataclasses
from datetime import date, time, timedelta
from pathlib import Path

from localshows import billing, listings, state
from localshows.alerts import Alerts
from localshows.config import Venue
from localshows.fuzzy import normalize
from localshows.match_report import contexts
from localshows.matching import match_act, overrides_from
from localshows.models import Listing
from localshows.playlists import check_change, track_list
from localshows.songs import pick_songs

RECHECK = timedelta(days=7)
LOGIN_REMINDER = timedelta(days=150)


def _listing_to_json(item: Listing) -> dict:
    data = dataclasses.asdict(item)
    data["day"] = item.day.isoformat()
    data["start"] = item.start.strftime("%H:%M") if item.start else None
    data["lineup"] = list(item.lineup)
    data.pop("page_text", None)  # big, and only matters on the day it's read
    return data


def _listing_from_json(data: dict) -> Listing:
    data = dict(data)
    data["day"] = date.fromisoformat(data["day"])
    data["start"] = time.fromisoformat(data["start"]) if data.get("start") else None
    data["lineup"] = tuple(data.get("lineup") or ())
    return Listing(**data)


def _fresh(entry: dict | None, today: date) -> bool:
    return bool(entry) and date.fromisoformat(entry["checked"]) > today - RECHECK


def playlist_name(venue: Venue) -> str:
    return f"Upcoming at {venue.name} ({venue.town})"


def playlist_description(venue: Venue) -> str:
    return (
        f"Songs by the acts coming to {venue.name} in {venue.town}, NY, in show order: "
        "each night's headliner first, then the openers. Refreshed daily."
    )


def run(
    root: Path, venues: list[Venue], today: date, web, spotify, user, alerts: Alerts
) -> list[str]:
    state_dir = root / "state"
    out: list[str] = []

    # 1. Listings, falling back on the last good ones for any venue that can't be read.
    result = listings.collect(venues, web, today, write_ups=True)
    saved = state.load(state_dir / "shows.json", {})
    all_listings = list(result.listings)
    for venue in venues:
        title = f"Can't read {venue.name}"
        if venue.id in result.failures:
            out.append(f"not read: {venue.name}: {result.failures[venue.id]}")
            kept = [_listing_from_json(x) for x in saved.get(venue.id, [])]
            kept = [x for x in kept if x.day >= today]
            all_listings += kept
            alerts.raise_(
                title,
                f"LocalShows couldn't read {venue.name}'s listings ({venue.url}):\n\n"
                f"    {result.failures[venue.id]}\n\n"
                f"Its playlist keeps the {len(kept)} upcoming shows from the last good read. "
                "This closes by itself once the site reads again; if the site has changed, "
                "its reader needs updating.",
            )
        else:
            saved[venue.id] = [_listing_to_json(x) for x in result.listings if x.venue == venue.id]
            alerts.resolve(title, "Read again successfully.")
    shows = billing.parse_all(all_listings)

    # 2. Artists, from the weekly cache where possible.
    matches = state.load(state_dir / "matches.json", {})
    overrides = overrides_from(state.load(root / "config" / "overrides.json", {}))
    for key, (act, _show, context) in contexts(shows).items():
        if _fresh(matches.get(key), today):
            continue
        found = match_act(act, context, spotify, overrides, today)
        matches[key] = {
            "status": found.status,
            "artist": found.artist.id if found.status == "matched" and found.artist else None,
            "how": found.how,
            "checked": today.isoformat(),
        }

    # 3. Songs, likewise cached; headliners get more than openers.
    songs = state.load(state_dir / "songs.json", {})

    def songs_for(name: str, role: str) -> list[str]:
        artist = (matches.get(normalize(name)) or {}).get("artist")
        if not artist:
            return []
        key = f"{artist}:{'headliner' if role == 'headliner' else 'support'}"
        if not _fresh(songs.get(key), today):
            picks = pick_songs(artist, spotify.artist_name(artist), role, spotify, today)
            songs[key] = {"tracks": [p.track_id for p in picks], "checked": today.isoformat()}
        return songs[key]["tracks"]

    # 4. Playlists.
    playlists = state.load(state_dir / "playlists.json", {})
    for venue in venues:
        venue_shows = [s for s in shows if s.listing.venue == venue.id]
        tracks = track_list(venue_shows, songs_for)
        entry = playlists.get(venue.id, {})
        playing = len([s for s in venue_shows if not s.skipped])
        line = f"{venue.name}: {playing} shows, {len(tracks)} songs"
        hold = f"Hold: {venue.name} playlist change"
        verdict = check_change(entry.get("tracks", []), tracks, today)
        if not verdict.apply and not alerts.approved(hold):
            alerts.raise_(
                hold,
                f"Tonight's update to the {venue.name} playlist {verdict.reason}, so it was "
                "held and the playlist left as it was. A venue site that half-loaded can "
                "look like this.\n\nIf the change is right (say, a run of shows was "
                "canceled), add the `approved` label to this issue and the next run will "
                "apply it. Otherwise leave it; it clears once the listings look normal.",
            )
            out.append(f"{line}: HELD ({verdict.reason})")
            continue
        alerts.resolve(hold, "Applied.")
        if user is None:
            out.append(f"{line}: not synced (no Spotify login yet)")
            continue
        if not tracks and not entry.get("playlist"):
            out.append(f"{line}: no playlist needed yet")
            continue
        playlist = entry.get("playlist")
        if playlist and not user.playlist_exists(playlist):
            playlist = None
        created = playlist is None
        if created:
            playlist = user.create_playlist(playlist_name(venue), playlist_description(venue))
        ids = [track for _, track in tracks]
        if created or ids != [track for _, track in entry.get("tracks", [])]:
            user.replace_tracks(playlist, ids)
            out.append(f"{line}: {'created' if created else 'updated'}")
        else:
            out.append(f"{line}: unchanged")
        playlists[venue.id] = {
            "playlist": playlist,
            "tracks": [list(pair) for pair in tracks],
            "updated": today.isoformat(),
        }

    # 5. Spotify login health.
    login_title = "Finish setup: log in to Spotify"
    expiring = "Spotify login expires soon"
    if user is None:
        alerts.raise_(
            login_title,
            "LocalShows is reading listings and picking songs, but can't build playlists "
            "until it can act as you on Spotify. On your computer, in the repo:\n\n"
            "    .venv/bin/localshows login\n    gh secret set -f .env\n\n"
            "The first command opens Spotify in your browser; the second hands the saved "
            "login to the nightly run.",
        )
    else:
        alerts.resolve(login_title, "Logged in.")
        logged_in = state.load(state_dir / "auth.json", {}).get("spotify_login")
        if logged_in and today - date.fromisoformat(logged_in) > LOGIN_REMINDER:
            alerts.raise_(
                expiring,
                f"The Spotify login from {logged_in} stops working after six months. "
                "Renew it:\n\n    .venv/bin/localshows login\n    gh secret set -f .env\n\n"
                "then commit the updated state/auth.json.",
            )
        else:
            alerts.resolve(expiring, "Renewed.")
        if user.rotated_refresh_token:
            alerts.raise_(
                "Spotify issued a new login token",
                "Spotify replaced the saved login token during tonight's run. The old one "
                "may stop working. Renew the login:\n\n    .venv/bin/localshows login\n"
                "    gh secret set -f .env",
            )

    state.save(state_dir / "shows.json", saved)
    state.save(state_dir / "matches.json", matches)
    state.save(state_dir / "songs.json", songs)
    state.save(state_dir / "playlists.json", playlists)
    return out + alerts.log
