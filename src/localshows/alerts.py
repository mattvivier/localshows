"""Alerts as GitHub issues. Outside GitHub Actions they're printed instead.

Each alert is an issue with the "localshows" label and a fixed title, so a run can find it
again: to avoid duplicates, to close it once the problem is gone, or to see whether the
"approved" label has been added to a held playlist change.
"""

import os

import requests

LABEL = "localshows"
APPROVED = "approved"


class Alerts:
    def __init__(self, token: str = "", repo: str = "", session=None):
        self.token = token or os.environ.get("GITHUB_TOKEN", "")
        self.repo = repo or os.environ.get("GITHUB_REPOSITORY", "")
        self.session = session or requests.Session()
        self._open: dict[str, dict] | None = None
        self.log: list[str] = []

    @property
    def live(self) -> bool:
        return bool(self.token and self.repo)

    def _call(self, method: str, path: str, **kwargs):
        response = self.session.request(
            method,
            f"https://api.github.com/repos/{self.repo}{path}",
            headers={
                "Authorization": f"Bearer {self.token}",
                "Accept": "application/vnd.github+json",
            },
            timeout=30,
            **kwargs,
        )
        response.raise_for_status()
        return response.json() if response.content else {}

    def open_issues(self) -> dict[str, dict]:
        if self._open is None:
            self._open = {}
            if self.live:
                issues = self._call(
                    "GET", "/issues", params={"labels": LABEL, "state": "open", "per_page": 100}
                )
                self._open = {issue["title"]: issue for issue in issues}
        return self._open

    def raise_(self, title: str, body: str) -> None:
        """Open the issue unless it's already open."""
        self.log.append(f"ALERT: {title}")
        if not self.live or title in self.open_issues():
            return
        issue = self._call(
            "POST", "/issues", json={"title": title, "body": body, "labels": [LABEL]}
        )
        self.open_issues()[title] = issue

    def resolve(self, title: str, comment: str) -> None:
        """Close the issue, if it's open."""
        issue = self.open_issues().get(title)
        if not issue:
            return
        self.log.append(f"resolved: {title}")
        self._call("POST", f"/issues/{issue['number']}/comments", json={"body": comment})
        self._call("PATCH", f"/issues/{issue['number']}", json={"state": "closed"})
        del self.open_issues()[title]

    def approved(self, title: str) -> bool:
        issue = self.open_issues().get(title)
        return bool(issue) and any(label["name"] == APPROVED for label in issue.get("labels", []))
