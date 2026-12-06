"""Bardavon's site, which lists both of its theaters; keep the one this venue names."""

import re
from datetime import date

from bs4 import BeautifulSoup

from localshows.config import Venue
from localshows.models import Listing
from localshows.readers.common import clock, date_without_year, text_of
from localshows.web import ReadError, Web

_WHEN = re.compile(r"^(\w+day), (\w{3}) (\d{1,2})\b")


def extract(page: str, venue: Venue, today: date) -> list[Listing]:
    soup = BeautifulSoup(page, "html.parser")
    events = soup.select(".bard-home-page__event")
    if not events:
        raise ReadError("no shows found on Bardavon's page")
    listings = []
    for event in events:
        where = text_of(event.select_one(".bard-home-page__event-location")).lstrip("@ ").strip()
        if where.casefold() != venue.location.casefold():
            continue
        when_text = text_of(event.select_one(".bard-home-page__event-time"))
        found = _WHEN.match(when_text)
        if not found:
            raise ReadError(f"a Bardavon show has an unreadable date: {when_text!r}")
        title = text_of(event.select_one(".bard-home-page__event-title"))
        # "Catskill Ballet Theatre Presents": kept apart from the title so that it can mark
        # a ballet without being taken for the act.
        presenter = text_of(event.select_one(".bard-home-page__event-subtitle"))
        status = text_of(event.select_one(".bard-home-page__event-time-and-location"))
        if re.search(r"\bcancel+ed\b|\bpostponed\b", status, re.I):
            title = f"CANCELED - {title}"
        link = event.select_one("a.bard-home-page__event-button--more-info")
        listing = Listing(
            venue=venue.id,
            day=date_without_year(found[1], f"{found[2]} {found[3]}", today),
            start=clock(when_text),
            title=title,
            url=link["href"] if link else venue.url,
            support=presenter,
        )
        if listing not in listings:  # featured shows appear twice on the page
            listings.append(listing)
    return listings


def read(venue: Venue, web: Web, today: date) -> list[Listing]:
    return extract(web.get(venue.url), venue, today)
