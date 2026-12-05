"""Shared reader for any DICE venue page."""

import json
from datetime import date, datetime
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from localshows.config import Venue
from localshows.models import Listing
from localshows.readers.common import Partial
from localshows.web import ReadError, Web

LOCAL_TIME = ZoneInfo("America/New_York")


def extract_events(page: str) -> tuple[list[dict], bool]:
    """The upcoming events on the page, and whether DICE has more beyond them."""
    tag = BeautifulSoup(page, "html.parser").select_one("#__NEXT_DATA__")
    try:
        profile = json.loads(tag.string)["props"]["pageProps"]["profile"]
        sections = profile["sections"]
        has_events = profile["profile_has_events"]
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        raise ReadError("DICE's page data has changed shape") from error
    events, upcoming, more = [], False, False
    for section in sections:
        # Past shows can run to many pages; they don't matter.
        if section.get("key") == "past":
            continue
        upcoming |= section.get("key") == "upcoming"
        # More only through DICE's API, which robots.txt rules out. The page holds the
        # soonest ones, so the list is complete up to its last date.
        more |= bool(section.get("load_more"))
        events += section.get("events") or []
    # An empty "upcoming" section is a real answer; no section at all is not.
    if has_events and not events and not upcoming:
        raise ReadError("DICE says there are events, but none were found")
    return events, more


def extract_detail(page: str) -> dict:
    for tag in BeautifulSoup(page, "html.parser").select('script[type="application/ld+json"]'):
        try:
            data = json.loads(tag.string or "")
        except ValueError:
            continue
        for item in data if isinstance(data, list) else [data]:
            if isinstance(item, dict) and "Event" in str(item.get("@type")):
                return item
    raise ReadError("a DICE event page has no event data")


def to_listing(event: dict, detail: dict, venue: Venue) -> Listing:
    starts = datetime.fromisoformat(event["dates"]["event_start_date"]).astimezone(LOCAL_TIME)
    title = " ".join(event["name"].split())
    if event.get("status") in ("cancelled", "canceled", "postponed"):
        title = f"CANCELED - {title}"
    return Listing(
        venue=venue.id,
        day=starts.date(),
        start=starts.time().replace(tzinfo=None),
        title=title,
        url=detail.get("url") or f"https://dice.fm/event/{event['id']}",
        description=detail.get("description") or "",
        lineup=tuple(p["name"].strip() for p in detail.get("performer") or [] if p.get("name")),
    )


def read(venue: Venue, web: Web, today: date) -> list[Listing]:
    events, more = extract_events(web.get(venue.url))
    listings = []
    for event in events:
        detail = extract_detail(web.get(f"https://dice.fm/event/{event['id']}"))
        listings.append(to_listing(event, detail, venue))
    if more and listings:
        return Partial(listings, through=max(item.day for item in listings))
    return listings
