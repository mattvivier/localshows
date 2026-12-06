"""Pick songs for every matched act; the track list goes only to a local file."""

from collections import Counter
from datetime import date
from pathlib import Path

from localshows.match_report import contexts
from localshows.matching import ArtistMatch
from localshows.songs import Pick, pick_songs


def run(
    shows, matches: list[ArtistMatch], spotify, root: Path, today: date
) -> tuple[dict[str, list[Pick]], Path]:
    acts = {act.name: (act, show) for act, show, _ in contexts(shows).values()}
    picks: dict[str, list[Pick]] = {}
    lines = []
    for match in matches:
        if match.status != "matched" or not match.artist:
            continue
        act, show = acts[match.act]
        name = match.artist.name or match.name_used or act.name
        found = pick_songs(match.artist.id, name, act.role, spotify, today)
        picks[match.act] = found
        lines.append(f"{act.name}  ({act.role}; Spotify: {name})")
        lines += [
            f"    {p.why:7} {p.title}  https://open.spotify.com/track/{p.track_id}" for p in found
        ]
        lines.append("")
    path = root / "local" / "songs.txt"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return picks, path


def summary(picks: dict[str, list[Pick]]) -> str:
    sizes = Counter(len(found) for found in picks.values())
    why = Counter(p.why for found in picks.values() for p in found)
    out = [
        f"{len(picks)} matched acts, {sum(len(f) for f in picks.values())} songs: "
        + ", ".join(f"{n} {w}" for w, n in why.most_common()),
        "songs per act: " + ", ".join(f"{k}:{sizes[k]}" for k in sorted(sizes)),
    ]
    if empty := [act for act, found in picks.items() if not found]:
        out.append("no songs: " + "; ".join(empty))
    return "\n".join(out)
