"""Pick each matched act's songs: their best-known, then their newest.

Everything comes from the one Spotify artist we matched, never from the name, so a
namesake's songs can't creep in. Best-known: that artist's tracks, most popular first.
Newest: the lead track of each of their latest releases. Older releases stand in when
there aren't enough of either.
"""

import re
from dataclasses import dataclass
from datetime import date, timedelta

from localshows.matching import same_song
from localshows.spotify import release_day

TOP = {"headliner": 3, "opener": 2, "guest": 2}
RECENT = {"headliner": 2, "opener": 1, "guest": 1}
RECENT_WINDOW = timedelta(days=3 * 365)

# Versions to pass over: "Ophelia (Live at the Fillmore)", "Ophelia - Remix".
_VERSION_LABEL = re.compile(r"\([^)]*\)|\[[^\]]*\]|\s-\s.*$")
_UNWANTED = re.compile(
    r"\b(?:live|remix|mix|karaoke|instrumental|commentary|interview|demo|rehearsal|skit)\b",
    re.I,
)


@dataclass(frozen=True)
class Pick:
    track_id: str
    title: str  # for the local report only
    why: str  # "top", "recent" or "latest"


def unwanted(title: str) -> bool:
    return any(_UNWANTED.search(label) for label in _VERSION_LABEL.findall(title))


def _credited(track: dict, artist_id: str) -> bool:
    return any(artist.get("id") == artist_id for artist in track.get("artists", []))


def _playable(track: dict) -> bool:
    return track.get("is_playable") is not False


class _Picker:
    def __init__(self, artist_id: str):
        self.artist_id = artist_id
        self.picks: list[Pick] = []
        self._songs: list[str] = []

    def fits(self, track: dict) -> bool:
        title = track.get("name", "")
        return (
            bool(track.get("id"))
            and _credited(track, self.artist_id)
            and _playable(track)
            and not unwanted(title)
            and not any(same_song(title, seen) for seen in self._songs)
        )

    def add(self, track: dict, why: str) -> None:
        self.picks.append(Pick(track["id"], track["name"], why))
        self._songs.append(track["name"])


def pick_songs(artist_id: str, name: str, role: str, spotify, today: date) -> list[Pick]:
    top, recent = TOP.get(role, 2), RECENT.get(role, 1)
    picker = _Picker(artist_id)

    for track in spotify.artist_tracks(artist_id, name):
        if len(picker.picks) >= top:
            break
        if picker.fits(track):
            picker.add(track, "top")

    # Newest releases: one song from each (the lead track, usually the single).
    wanted = top + recent
    for release in spotify.releases(artist_id):
        if len(picker.picks) >= wanted:
            break
        day = release_day(release.get("release_date", ""))
        is_recent = day is not None and day >= today - RECENT_WINDOW
        if not is_recent and len(picker.picks) >= top:
            break  # older releases only stand in for missing best-known songs
        for track in spotify.release_tracks(release["id"]):
            if picker.fits(track):
                picker.add(track, "recent" if is_recent else "latest")
                break
    return picker.picks
