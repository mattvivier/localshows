"""Unicorn Bar's calendar page."""

import re
from datetime import date

from bs4 import BeautifulSoup

from localshows.config import Venue
from localshows.models import Listing
from localshows.readers.common import clock, date_without_year, text_of
from localshows.web import ReadError, Web

_WHEN = re.compile(r"^(\w+day), (\w{3})\w* (\d{1,2})\b")


def extract(page: str, venue: Venue, today: date) -> list[Listing]:
    soup = BeautifulSoup(page, "html.parser")
    if soup.select_one(".calendar-item-list, .calendar-month-group") is None:
        raise ReadError("no calendar found on Unicorn Bar's page")
    listings = []
    for item in soup.select(".calendar-item"):
        panel = item.select_one(".calendar-item-panel")
        paragraphs = panel.select("p") if panel else []
        when_text = text_of(paragraphs[0]) if paragraphs else ""
        found = _WHEN.match(when_text)
        if not found:
            raise ReadError(f"an Unicorn Bar event has an unreadable date: {when_text!r}")
        link = item.select_one("a.read-more[href], a[href]")
        listings.append(
            Listing(
                venue=venue.id,
                day=date_without_year(found[1], f"{found[2]} {found[3]}", today),
                start=clock(when_text),
                title=text_of(item.select_one("h3")),
                url=link["href"] if link else venue.url,
                description=re.sub(r"\s*Read More$", "", text_of(paragraphs[-1]))
                if len(paragraphs) > 1
                else "",
            )
        )
    return listings


def read(venue: Venue, web: Web, today: date) -> list[Listing]:
    return extract(web.get(venue.url), venue, today)
