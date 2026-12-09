import re

from datetime import (
    datetime,
    timedelta,
    timezone,
)

import httpx

from sentinel_ai.schemas.evidence import (
    ChangeEvidence,
)


REPOSITORY_PATTERN = re.compile(
    r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$"
)


class GitHubClient:

    def __init__(
        self,
        repository: str,
        token: str | None = None,
        timeout: float = 5.0,
    ):

        if not REPOSITORY_PATTERN.fullmatch(
            repository
        ):
            raise ValueError(
                "Invalid GitHub repository"
            )

        if any(
            part in {".", ".."}
            for part in repository.split("/")
        ):
            raise ValueError(
                "Invalid repository path"
            )

        self.repository = repository
        self.timeout = timeout

        self.headers = {
            "Accept": "application/vnd.github+json",
        }

        if token:
            self.headers[
                "Authorization"
            ] = f"Bearer {token}"

    async def get_recent_commits(
        self,
        lookback_hours: int = 24,
        limit: int = 10,
    ) -> list[ChangeEvidence]:

        if not 1 <= lookback_hours <= 168:
            raise ValueError("Invalid lookback")

        if not 1 <= limit <= 20:
            raise ValueError("Invalid limit")

        since = datetime.now(
            timezone.utc
        ) - timedelta(
            hours=lookback_hours
        )

        async with httpx.AsyncClient(
            timeout=self.timeout,
            headers=self.headers,
            follow_redirects=False,
        ) as client:

            response = await client.get(
                (
                    "https://api.github.com/repos/"
                    f"{self.repository}/commits"
                ),
                params={
                    "since": since.isoformat(),
                    "per_page": limit,
                },
            )

            response.raise_for_status()

        return [
            ChangeEvidence(
                commit_sha=item["sha"],
                message=item["commit"][
                    "message"
                ][:500],
                committed_at=item["commit"][
                    "committer"
                ]["date"],
                url=item["html_url"],
            )
            for item in response.json()
        ][:limit]