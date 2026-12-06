"""Rough Draft Bar & Books: a Squarespace events block whose plain list sits in <noscript>."""

import re
from datetime import date, datetime
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from localshows.config import Venue
from localshows.models import Listing
from localshows.readers.common import clock, text_of
from localshows.web import ReadError, Web

_DAY = re.compile(r"\w+day, (\w+ \d{1,2}, \d{4})")


def extract(page: str, venue: Venue) -> list[Listing]:
    soup = BeautifulSoup(page, "html.parser")
    listings, found_list = [], False
    for block in soup.find_all("noscript"):
        for item in BeautifulSoup(block.decode_contents(), "html.parser").select("li"):
            heading = item.find("h1")
            if not heading or not heading.a:
                continue
            found_list = True
            parts = item.find_all("div", recursive=False)
            when_text = text_of(parts[1]) if len(parts) > 1 else ""
            day = _DAY.search(when_text)
            if not day:
                raise ReadError(f"a Rough Draft event has an unreadable date: {when_text!r}")
            listings.append(
                Listing(
                    venue=venue.id,
                    day=datetime.strptime(day[1], "%B %d, %Y").date(),
                    start=clock(when_text),
                    title=text_of(heading),
                    url=urljoin(venue.url, heading.a["href"]),
                    description=text_of(parts[-1]) if len(parts) > 3 else "",
                )
            )
    if not found_list:
        raise ReadError("no events list found on Rough Draft's page")
    return listings


def read(venue: Venue, web: Web, today: date) -> list[Listing]:
    return extract(web.get(venue.url), venue)
