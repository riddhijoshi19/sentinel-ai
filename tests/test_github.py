from unittest.mock import AsyncMock, patch

import httpx
import pytest

from sentinel_ai.integrations.github import (
    GitHubClient,
)


def test_invalid_repository_rejected():

    with pytest.raises(ValueError):

        GitHubClient(
            repository="https://example.com"
        )


@pytest.mark.asyncio
async def test_recent_commits():

    payload = [
        {
            "sha": "a" * 40,
            "commit": {
                "message": "Update database settings",
                "committer": {
                    "date": "2026-12-08T10:00:00Z"
                },
            },
            "html_url": (
                "https://github.com/example/"
                "sentinel-ai/commit/" + "a" * 40
            ),
        }
    ]

    response = httpx.Response(
        status_code=200,
        json=payload,
        request=httpx.Request(
            "GET",
            "https://api.github.com",
        ),
    )

    with patch(
        "sentinel_ai.integrations.github."
        "httpx.AsyncClient"
    ) as client_class:

        client = (
            client_class.return_value
            .__aenter__.return_value
        )

        client.get = AsyncMock(
            return_value=response
        )

        github = GitHubClient(
            repository="example/sentinel-ai"
        )

        commits = await github.get_recent_commits()

        assert len(commits) == 1

        assert commits[0].commit_sha == "a" * 40

        assert commits[0].source == "github"