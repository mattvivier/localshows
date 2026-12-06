"""Turn shows into each venue's track list, and decide whether a change is safe to apply.

Order: shows by date and time; within a show, the headliner, then openers, then guests.
A song already in the list (a repeat night) isn't added twice.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, time

from localshows.models import Show

# Changes bigger than this, not explained by shows that simply passed, wait for approval.
MOST_REMOVED = 0.3
# Below this many upcoming songs, a big swing is normal and not worth holding.
SMALL = 10


def track_list(
    shows: list[Show], songs_for: Callable[[str, str], list[str]]
) -> list[tuple[str, str]]:
    """[(show day, track id)] for one venue. songs_for(act name, role) gives track ids."""
    order = sorted(
        (show for show in shows if not show.skipped),
        key=lambda show: (show.listing.day, show.listing.start or time.min, show.listing.title),
    )
    seen, tracks = set(), []
    for show in order:
        for act in show.acts:
            for track_id in songs_for(act.name, act.role):
                if track_id not in seen:
                    seen.add(track_id)
                    tracks.append((show.listing.day.isoformat(), track_id))
    return tracks


@dataclass
class Verdict:
    apply: bool
    reason: str = ""
    removed: int = 0
    upcoming: int = 0


def check_change(old: list[list[str]], new: list[tuple[str, str]], today: date) -> Verdict:
    """Hold a change that drops too many upcoming songs, or empties the playlist."""
    still_ahead = {track for day, track in old if date.fromisoformat(day) >= today}
    kept = {track for _, track in new}
    removed = len(still_ahead - kept)
    verdict = Verdict(True, removed=removed, upcoming=len(still_ahead))
    if still_ahead and not new:
        verdict.apply, verdict.reason = False, "would leave the playlist empty"
    elif len(still_ahead) >= SMALL and removed / len(still_ahead) > MOST_REMOVED:
        verdict.apply = False
        verdict.reason = f"would drop {removed} of {len(still_ahead)} songs for shows still ahead"
    return verdict
