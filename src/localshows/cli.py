"""Command line entry point."""

import argparse
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from localshows import listings, login, match_report, pipeline, report, secrets, song_report
from localshows.alerts import Alerts
from localshows.config import load_venues
from localshows.spotify import Spotify
from localshows.spotify_user import SpotifyUser
from localshows.web import Web


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="localshows")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="repo directory")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("venues", help="list the configured venues")
    dry_run = commands.add_parser(
        "dry-run", help="print the next 12 months of shows; never touches Spotify"
    )
    dry_run.add_argument("--venue", action="append", help="only this venue id (repeatable)")
    match = commands.add_parser(
        "match", help="find each act's Spotify artist; details go to local/matches.txt"
    )
    match.add_argument("--venue", action="append", help="only this venue id (repeatable)")
    songs = commands.add_parser(
        "songs", help="match acts and pick their songs; details go to local/songs.txt"
    )
    songs.add_argument("--venue", action="append", help="only this venue id (repeatable)")
    nightly = commands.add_parser(
        "run", help="the nightly run: listings, artists, songs, playlists, alerts"
    )
    nightly.add_argument("--venue", action="append", help="only this venue id (repeatable)")
    commands.add_parser("login", help="log in to Spotify once, so playlists can be made")
    args = parser.parse_args(argv)

    venues = load_venues(args.root)
    if args.command == "venues":
        for venue in venues:
            print(f"{venue.name:20} {venue.town:12} {venue.url}")
        return 0

    if args.command in ("login", "run"):
        keys = secrets.load_env(args.root)
        client_id, client_secret = secrets.require(
            keys, "SPOTIFY_CLIENT_ID", "SPOTIFY_CLIENT_SECRET"
        )
        if args.command == "login":
            login.login(args.root, client_id, client_secret)
            return 0

    if args.venue:
        if unknown := set(args.venue) - {venue.id for venue in venues}:
            parser.error(f"unknown venue: {', '.join(sorted(unknown))}")
        venues = [venue for venue in venues if venue.id in args.venue]
    today = datetime.now(ZoneInfo("America/New_York")).date()
    if args.command == "run":
        refresh = keys.get("SPOTIFY_REFRESH_TOKEN")
        user = SpotifyUser(client_id, client_secret, refresh) if refresh else None
        lines = pipeline.run(
            args.root, venues, today, Web(), Spotify(client_id, client_secret), user, Alerts()
        )
        print("\n".join(lines))
        return 0

    result = listings.collect(venues, Web(), today, write_ups=args.command != "dry-run")
    if args.command == "dry-run":
        print(report.render(result, venues))
        return 1 if result.failures else 0

    keys = secrets.load_env(args.root)
    client_id, client_secret = secrets.require(keys, "SPOTIFY_CLIENT_ID", "SPOTIFY_CLIENT_SECRET")
    for venue_id, error in result.failures.items():
        print(f"not read: {venue_id}: {error}")
    for venue_id, missing in result.no_write_up.items():
        print(f"{venue_id}: {missing} show pages had no write-up")
    spotify = Spotify(client_id, client_secret)
    found, path = match_report.run(result.shows, spotify, args.root, today)
    print(match_report.summary(found))
    print(f"details: {path}")
    if args.command == "songs":
        picks, path = song_report.run(result.shows, found, spotify, args.root, today)
        print(song_report.summary(picks))
        print(f"details: {path}")
    return 1 if result.failures else 0
