"""Feed order (20 Dec 2026, owner): members' recent posts come before VidhiSangh's official posts."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import update

from app.modules.network.models import Post, PostVisibility
from app.modules.network.official import OFFICIAL_AUTHOR_ID, OFFICIAL_HEADLINE, OFFICIAL_NAME
from app.modules.network.repository import MEMBER_POSTS_FIRST_DAYS
from tests.test_network_blocks import _member

pytestmark = pytest.mark.asyncio
API = "/api/v1"


async def test_recent_member_posts_come_before_official_posts_then_by_date(
    client: AsyncClient, strong_password: str, session_factory,
) -> None:
    rao, _ = await _member(client, strong_password, "rao@example.com", "Adv. Rao")
    sen, _ = await _member(client, strong_password, "sen@example.com", "Adv. Sen")
    now = datetime.now(UTC)
    ids = {}
    for key, author, ago in (("fresh", sen, timedelta(hours=20)), ("old", sen, timedelta(days=MEMBER_POSTS_FIRST_DAYS + 2))):
        r = await client.post(f"{API}/network/posts", headers=author, json={"content": f"Sen {key}", "visibility": "public"})
        assert r.status_code == 201, r.text
        ids[key] = r.json()["id"]
    async with session_factory() as s:
        for key, ago in (("fresh", timedelta(hours=20)), ("old", timedelta(days=MEMBER_POSTS_FIRST_DAYS + 2))):
            await s.execute(update(Post).where(Post.id == uuid.UUID(ids[key])).values(created_at=now - ago))
        for key, ago in (("official_new", timedelta(hours=1)), ("official_older", timedelta(days=MEMBER_POSTS_FIRST_DAYS + 1))):
            post = Post(author_id=OFFICIAL_AUTHOR_ID, author_name=OFFICIAL_NAME, author_headline=OFFICIAL_HEADLINE,
                        content=key, visibility=PostVisibility.PUBLIC, hashtags=[])
            s.add(post)
            await s.flush()
            post.created_at = now - ago
            ids[key] = str(post.id)
        await s.commit()

    feed = [p["id"] for p in (await client.get(f"{API}/network/feed", headers=rao)).json()]
    order = [k for k in ("fresh", "official_new", "official_older", "old") if ids[k] in feed]
    assert order == ["fresh", "official_new", "official_older", "old"]
    assert feed.index(ids["fresh"]) < feed.index(ids["official_new"]), "a member's post from yesterday beats today's official post"
    # Paging keeps the same order with no repeats.
    p1 = [p["id"] for p in (await client.get(f"{API}/network/feed", headers=rao, params={"size": 2})).json()]
    p2 = [p["id"] for p in (await client.get(f"{API}/network/feed", headers=rao, params={"size": 2, "page": 2})).json()]
    assert p1 + p2 == feed[:4]
