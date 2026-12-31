"""Groups / communities / firm-pages module tests (cross-tenant global layer)."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.asyncio

API = "/api/v1"


async def _register(client: AsyncClient, org: str, email: str, pw: str) -> dict:
    resp = await client.post(
        f"{API}/auth/register",
        json={
            "organisation_name": org,
            "full_name": f"Adv. {email.split('@')[0].title()}",
            "email": email,
            "password": pw,
            "accept_terms": True,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _user(client: AsyncClient, org: str, email: str, pw: str) -> tuple[dict, dict]:
    tokens = await _register(client, org, email, pw)
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    me = (await client.get(f"{API}/auth/me", headers=headers)).json()
    return headers, me


async def _create_group(client: AsyncClient, headers: dict, **overrides) -> dict:
    body = {"name": "Arbitration Circle", "description": "For arbitration nerds."}
    body.update(overrides)
    resp = await client.post(f"{API}/groups", headers=headers, json=body)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def test_create_group_makes_creator_owner(client: AsyncClient, strong_password: str) -> None:
    headers, _ = await _user(client, "Firm A", "owner@firma.co", strong_password)
    group = await _create_group(client, headers)
    assert group["my_role"] == "owner"
    assert group["my_status"] == "active"
    assert group["member_count"] == 1
    assert group["slug"]  # auto-derived from name

    mine = await client.get(f"{API}/groups/mine", headers=headers)
    assert any(g["id"] == group["id"] for g in mine.json())


async def test_public_group_join_is_cross_tenant(client: AsyncClient, strong_password: str) -> None:
    h1, _ = await _user(client, "Firm A", "a@firma.co", strong_password)
    h2, me2 = await _user(client, "Firm B", "b@firmb.co", strong_password)
    group = await _create_group(client, h1)

    # User 2 (tenant B) discovers the public group created in tenant A.
    discover = await client.get(f"{API}/groups", headers=h2)
    assert any(g["id"] == group["id"] for g in discover.json())

    join = await client.post(f"{API}/groups/{group['id']}/join", headers=h2)
    assert join.status_code == 200, join.text
    assert join.json()["status"] == "active"

    # Duplicate join is rejected.
    dup = await client.post(f"{API}/groups/{group['id']}/join", headers=h2)
    assert dup.status_code == 409

    got = await client.get(f"{API}/groups/{group['id']}", headers=h2)
    assert got.json()["member_count"] == 2
    assert got.json()["my_role"] == "member"

    members = await client.get(f"{API}/groups/{group['id']}/members", headers=h1)
    assert {m["user_id"] for m in members.json()} >= {me2["id"]}


async def test_private_group_requires_approval(client: AsyncClient, strong_password: str) -> None:
    h1, _ = await _user(client, "Firm A", "priv@firma.co", strong_password)
    h2, me2 = await _user(client, "Firm B", "seeker@firmb.co", strong_password)
    group = await _create_group(client, h1, name="Private Bench", visibility="private")

    req = await client.post(f"{API}/groups/{group['id']}/join", headers=h2)
    assert req.status_code == 200
    assert req.json()["status"] == "pending"

    # Pending members are not counted and not listed as members.
    got = await client.get(f"{API}/groups/{group['id']}", headers=h1)
    assert got.json()["member_count"] == 1
    members = await client.get(f"{API}/groups/{group['id']}/members", headers=h1)
    assert me2["id"] not in {m["user_id"] for m in members.json()}

    # Owner sees and approves the request.
    pending = await client.get(f"{API}/groups/{group['id']}/requests", headers=h1)
    assert any(m["user_id"] == me2["id"] for m in pending.json())
    approve = await client.post(
        f"{API}/groups/{group['id']}/members/{me2['id']}/approve", headers=h1
    )
    assert approve.status_code == 200
    assert approve.json()["status"] == "active"

    got = await client.get(f"{API}/groups/{group['id']}", headers=h1)
    assert got.json()["member_count"] == 2


async def test_group_post_and_like(client: AsyncClient, strong_password: str) -> None:
    h1, _ = await _user(client, "Firm A", "poster@firma.co", strong_password)
    h2, _ = await _user(client, "Firm B", "liker@firmb.co", strong_password)
    group = await _create_group(client, h1)
    await client.post(f"{API}/groups/{group['id']}/join", headers=h2)

    post = await client.post(
        f"{API}/groups/{group['id']}/posts",
        headers=h1,
        json={"content": "Welcome to the circle!"},
    )
    assert post.status_code == 201, post.text
    post_id = post.json()["id"]

    like = await client.put(f"{API}/groups/posts/{post_id}/like", headers=h2)
    assert like.status_code == 204

    posts = await client.get(f"{API}/groups/{group['id']}/posts", headers=h2)
    item = next(p for p in posts.json() if p["id"] == post_id)
    assert item["like_count"] == 1
    assert item["liked"] is True

    # Unlike is idempotent-safe and decrements.
    assert (await client.delete(f"{API}/groups/posts/{post_id}/like", headers=h2)).status_code == 204
    posts = await client.get(f"{API}/groups/{group['id']}/posts", headers=h1)
    assert next(p for p in posts.json() if p["id"] == post_id)["like_count"] == 0


async def test_group_post_comments(client: AsyncClient, strong_password: str) -> None:
    h1, _ = await _user(client, "Firm A", "cposter@firma.co", strong_password)
    h2, me2 = await _user(client, "Firm B", "cmenter@firmb.co", strong_password)
    group = await _create_group(client, h1)
    await client.post(f"{API}/groups/{group['id']}/join", headers=h2)

    post_id = (
        await client.post(
            f"{API}/groups/{group['id']}/posts", headers=h1, json={"content": "Discuss?"}
        )
    ).json()["id"]

    comment = await client.post(
        f"{API}/groups/posts/{post_id}/comments", headers=h2, json={"body": "Good point."}
    )
    assert comment.status_code == 201, comment.text
    comment_id = comment.json()["id"]

    # comment_count reflected on the post; comment listed.
    posts = await client.get(f"{API}/groups/{group['id']}/posts", headers=h1)
    assert next(p for p in posts.json() if p["id"] == post_id)["comment_count"] == 1
    listed = await client.get(f"{API}/groups/posts/{post_id}/comments", headers=h1)
    assert [c["body"] for c in listed.json()] == ["Good point."]

    # Author deletes their own comment; count decrements.
    assert (await client.delete(f"{API}/groups/comments/{comment_id}", headers=h2)).status_code == 204
    posts = await client.get(f"{API}/groups/{group['id']}/posts", headers=h1)
    assert next(p for p in posts.json() if p["id"] == post_id)["comment_count"] == 0


async def test_non_member_cannot_comment(client: AsyncClient, strong_password: str) -> None:
    h1, _ = await _user(client, "Firm A", "cin@firma.co", strong_password)
    h2, _ = await _user(client, "Firm B", "cout@firmb.co", strong_password)
    group = await _create_group(client, h1)
    post_id = (
        await client.post(
            f"{API}/groups/{group['id']}/posts", headers=h1, json={"content": "Members only."}
        )
    ).json()["id"]

    resp = await client.post(
        f"{API}/groups/posts/{post_id}/comments", headers=h2, json={"body": "hi"}
    )
    assert resp.status_code == 403


async def test_non_member_cannot_read_or_post(client: AsyncClient, strong_password: str) -> None:
    h1, _ = await _user(client, "Firm A", "in@firma.co", strong_password)
    h2, _ = await _user(client, "Firm B", "out@firmb.co", strong_password)
    group = await _create_group(client, h1)

    assert (await client.get(f"{API}/groups/{group['id']}/posts", headers=h2)).status_code == 403
    resp = await client.post(
        f"{API}/groups/{group['id']}/posts", headers=h2, json={"content": "sneaking in"}
    )
    assert resp.status_code == 403


async def test_moderation_role_and_removal(client: AsyncClient, strong_password: str) -> None:
    h1, _ = await _user(client, "Firm A", "boss@firma.co", strong_password)
    h2, me2 = await _user(client, "Firm B", "mod@firmb.co", strong_password)
    h3, me3 = await _user(client, "Firm C", "member@firmc.co", strong_password)
    group = await _create_group(client, h1)
    await client.post(f"{API}/groups/{group['id']}/join", headers=h2)
    await client.post(f"{API}/groups/{group['id']}/join", headers=h3)

    # A plain member cannot moderate.
    forbidden = await client.delete(
        f"{API}/groups/{group['id']}/members/{me3['id']}", headers=h2
    )
    assert forbidden.status_code == 403

    # Owner promotes user 2 to admin, who may then remove user 3.
    promote = await client.post(
        f"{API}/groups/{group['id']}/members/{me2['id']}/role",
        headers=h1,
        json={"role": "admin"},
    )
    assert promote.status_code == 200
    assert promote.json()["role"] == "admin"

    removed = await client.delete(
        f"{API}/groups/{group['id']}/members/{me3['id']}", headers=h2
    )
    assert removed.status_code == 204
    got = await client.get(f"{API}/groups/{group['id']}", headers=h1)
    assert got.json()["member_count"] == 2  # owner + admin


async def test_invite_accept_flow(client: AsyncClient, strong_password: str) -> None:
    # Every registered user gets a global network identity, so they are
    # invitable from day one.
    h1, _ = await _user(client, "Firm A", "inviter@firma.co", strong_password)
    h2, me2 = await _user(client, "Firm B", "invitee@firmb.co", strong_password)
    group = await _create_group(client, h1, name="Invite Circle", visibility="private")

    invite = await client.post(f"{API}/groups/{group['id']}/invite/{me2['id']}", headers=h1)
    assert invite.status_code == 201, invite.text
    assert invite.json()["status"] == "invited"

    # Duplicate invite rejected; invited members are not yet counted.
    dup = await client.post(f"{API}/groups/{group['id']}/invite/{me2['id']}", headers=h1)
    assert dup.status_code == 409
    got = await client.get(f"{API}/groups/{group['id']}", headers=h1)
    assert got.json()["member_count"] == 1

    # Invitee sees and accepts the invitation.
    inbox = await client.get(f"{API}/groups/invitations", headers=h2)
    assert any(i["group_id"] == group["id"] for i in inbox.json())
    accept = await client.post(f"{API}/groups/{group['id']}/invitation/accept", headers=h2)
    assert accept.status_code == 200
    assert accept.json()["my_status"] == "active"

    got = await client.get(f"{API}/groups/{group['id']}", headers=h1)
    assert got.json()["member_count"] == 2
    members = await client.get(f"{API}/groups/{group['id']}/members", headers=h2)
    assert me2["id"] in {m["user_id"] for m in members.json()}


async def test_invite_guardrails_and_decline(client: AsyncClient, strong_password: str) -> None:
    h1, _ = await _user(client, "Firm A", "gowner@firma.co", strong_password)
    h2, me2 = await _user(client, "Firm B", "ginvitee@firmb.co", strong_password)
    h3, me3 = await _user(client, "Firm C", "gmember@firmc.co", strong_password)
    group = await _create_group(client, h1)

    # A non-member cannot invite.
    forbidden = await client.post(f"{API}/groups/{group['id']}/invite/{me3['id']}", headers=h2)
    assert forbidden.status_code == 403

    # Inviting someone who is already a member conflicts.
    await client.post(f"{API}/groups/{group['id']}/join", headers=h3)
    dup = await client.post(f"{API}/groups/{group['id']}/invite/{me3['id']}", headers=h1)
    assert dup.status_code == 409

    # Invitee declines; the invitation disappears and cannot be accepted.
    await client.post(f"{API}/groups/{group['id']}/invite/{me2['id']}", headers=h1)
    assert (await client.post(f"{API}/groups/{group['id']}/invitation/decline", headers=h2)).status_code == 204
    assert (await client.get(f"{API}/groups/invitations", headers=h2)).json() == []
    missing = await client.post(f"{API}/groups/{group['id']}/invitation/accept", headers=h2)
    assert missing.status_code == 404


async def test_owner_cannot_leave_and_slug_conflict(client: AsyncClient, strong_password: str) -> None:
    headers, _ = await _user(client, "Firm A", "solo@firma.co", strong_password)
    await _create_group(client, headers, slug="taken-slug")

    leave = await client.post(
        f"{API}/groups/{(await _lookup_group(client, headers))['id']}/leave", headers=headers
    )
    assert leave.status_code == 422

    dup = await client.post(
        f"{API}/groups",
        headers=headers,
        json={"name": "Another", "slug": "taken-slug"},
    )
    assert dup.status_code == 409


async def test_firm_page_records_tenant(client: AsyncClient, strong_password: str) -> None:
    headers, me = await _user(client, "Firm A", "firm@firma.co", strong_password)
    group = await _create_group(client, headers, name="Firm A Official", group_type="firm")
    assert group["group_type"] == "firm"
    assert group["tenant_id"] == me["tenant_id"]


async def _lookup_group(client: AsyncClient, headers: dict) -> dict:
    mine = await client.get(f"{API}/groups/mine", headers=headers)
    return mine.json()[0]


async def test_latest_posts_across_my_groups(client: AsyncClient, strong_password: str) -> None:
    h1, _ = await _user(client, "Firm C", "owner@firmc.co", strong_password)
    h2, me2 = await _user(client, "Firm D", "reader@firmd.co", strong_password)
    mine = await _create_group(client, h1, name="Ask a Senior")
    other = await _create_group(client, h1, name="Elsewhere Circle")
    await client.post(f"{API}/groups/{mine['id']}/join", headers=h2)
    for i in range(4):
        assert (await client.post(f"{API}/groups/{mine['id']}/posts", headers=h1, json={"content": f"Post {i}"})).status_code == 201
    await client.post(f"{API}/groups/{other['id']}/posts", headers=h1, json={"content": "Not for the reader"})
    liked = (await client.post(f"{API}/groups/{mine['id']}/posts", headers=h2, json={"content": "The reader's own post"})).json()
    await client.put(f"{API}/groups/posts/{liked['id']}/like", headers=h2)

    resp = await client.get(f"{API}/groups/mine/posts", headers=h2)
    assert resp.status_code == 200, resp.text
    items = resp.json()
    assert len(items) == 3                                   # 3 by default, newest first
    assert all(i["group_name"] == "Ask a Senior" and i["group_slug"] == mine["slug"] for i in items)
    assert all(i["content"] != "Not for the reader" for i in items)
    everything = (await client.get(f"{API}/groups/mine/posts", headers=h2, params={"limit": 10})).json()
    assert sorted(i["content"] for i in everything) == sorted([f"Post {i}" for i in range(4)] + ["The reader's own post"])
    stamps = [i["created_at"] for i in everything]
    assert stamps == sorted(stamps, reverse=True)
    by_content = {i["content"]: i for i in everything}
    assert by_content["The reader's own post"]["liked"] is True and by_content["Post 0"]["liked"] is False
    # Not a member of anything: an empty card, not an error.
    h3, _ = await _user(client, "Firm E", "lonely@firme.co", strong_password)
    assert (await client.get(f"{API}/groups/mine/posts", headers=h3)).json() == []


async def test_group_posts_carry_what_the_post_card_shows(client: AsyncClient, strong_password: str) -> None:
    """Group posts use the feed's post card (31 Dec 2026): the author's headline and tick as they stand,
    whether the viewer may open the profile, and how the two stand, so the card can offer Connect."""
    h1, me1 = await _user(client, "Card Firm A", "cardposter@firma.co", strong_password)
    h2, _ = await _user(client, "Card Firm B", "cardreader@firmb.co", strong_password)
    group = await _create_group(client, h1)
    assert (await client.post(f"{API}/groups/{group['id']}/join", headers=h2)).status_code in (200, 201)
    created = await client.post(f"{API}/groups/{group['id']}/posts", headers=h1, json={"content": "Welcome, colleagues."})
    assert created.status_code == 201, created.text

    async def card(headers: dict) -> dict:
        items = (await client.get(f"{API}/groups/{group['id']}/posts", headers=headers)).json()
        return next(p for p in items if p["id"] == created.json()["id"])

    seen = await card(h2)
    assert seen["author_profile"] is True and seen["author_relation"] == "none" and seen["author_verified"] is False
    assert "author_headline" in seen
    own = await card(h1)
    assert own["author_relation"] is None and own["author_profile"] is False
    # The member's own post carries their headline as it stands (a group post keeps no snapshot), also when just created.
    assert (await client.put(f"{API}/profiles/me", headers=h1, json={"headline": "Advocate, High Court"})).status_code == 200
    assert (await card(h1))["author_headline"] == "Advocate, High Court"
    fresh = await client.post(f"{API}/groups/{group['id']}/posts", headers=h1, json={"content": "A second note."})
    assert fresh.status_code == 201 and fresh.json()["author_headline"] == "Advocate, High Court"

    # A request sent from the card shows as pending the next time the posts load.
    assert (await client.post(f"{API}/network/connections/{me1['id']}", headers=h2, json={})).status_code == 201
    assert (await card(h2))["author_relation"] == "pending_out"


async def test_group_post_reactions_like_the_feed(client: AsyncClient, strong_password: str) -> None:
    """A group post takes the feed's five reactions (31 Dec 2026): one per member, a second choice replaces
    the first, the kinds come back most used first, and the older Like endpoints still work."""
    h1, _ = await _user(client, "React Firm A", "reactposter@firma.co", strong_password)
    h2, _ = await _user(client, "React Firm B", "reactone@firmb.co", strong_password)
    h3, _ = await _user(client, "React Firm C", "reacttwo@firmc.co", strong_password)
    group = await _create_group(client, h1)
    for h in (h2, h3):
        assert (await client.post(f"{API}/groups/{group['id']}/join", headers=h)).status_code in (200, 201)
    pid = (await client.post(f"{API}/groups/{group['id']}/posts", headers=h1, json={"content": "Elevated today."})).json()["id"]

    async def card(headers: dict) -> dict:
        return next(p for p in (await client.get(f"{API}/groups/{group['id']}/posts", headers=headers)).json() if p["id"] == pid)

    for h, kind in ((h1, "celebrate"), (h2, "celebrate"), (h3, "insightful")):
        assert (await client.put(f"{API}/groups/posts/{pid}/reaction", headers=h, json={"reaction": kind})).status_code == 204
    seen = await card(h3)
    assert seen["like_count"] == 3 and seen["reaction_types"] == ["celebrate", "insightful"]
    assert seen["my_reaction"] == "insightful" and seen["liked"] is True

    # A second choice replaces the first; the count does not move.
    assert (await client.put(f"{API}/groups/posts/{pid}/reaction", headers=h3, json={"reaction": "support"})).status_code == 204
    seen = await card(h3)
    assert seen["like_count"] == 3 and seen["my_reaction"] == "support" and "insightful" not in seen["reaction_types"]
    assert (await client.put(f"{API}/groups/posts/{pid}/reaction", headers=h3, json={"reaction": "applause"})).status_code == 422

    # Taking it back; then the older Like endpoint (apps that only know Like) makes a plain like.
    assert (await client.delete(f"{API}/groups/posts/{pid}/reaction", headers=h3)).status_code == 204
    seen = await card(h3)
    assert seen["like_count"] == 2 and seen["my_reaction"] is None and seen["liked"] is False
    assert (await client.put(f"{API}/groups/posts/{pid}/like", headers=h3)).status_code == 204
    assert (await card(h3))["my_reaction"] == "like"
    # Like from an older app does not overwrite a reaction already chosen.
    assert (await client.put(f"{API}/groups/posts/{pid}/like", headers=h2)).status_code == 204
    assert (await card(h2))["my_reaction"] == "celebrate" and (await card(h2))["like_count"] == 3

    # Someone outside the group cannot react.
    outsider, _ = await _user(client, "React Firm D", "reactout@firmd.co", strong_password)
    assert (await client.put(f"{API}/groups/posts/{pid}/reaction", headers=outsider, json={"reaction": "like"})).status_code in (403, 404)


async def test_group_post_saved_by_a_member(client: AsyncClient, strong_password: str) -> None:
    """Save on a group post: private to the member, listed with ``saved=true`` in that group only."""
    h1, _ = await _user(client, "Save Firm A", "saveposter@firma.co", strong_password)
    h2, _ = await _user(client, "Save Firm B", "savereader@firmb.co", strong_password)
    group = await _create_group(client, h1)
    assert (await client.post(f"{API}/groups/{group['id']}/join", headers=h2)).status_code in (200, 201)
    first = (await client.post(f"{API}/groups/{group['id']}/posts", headers=h1, json={"content": "Roster for January."})).json()["id"]
    second = (await client.post(f"{API}/groups/{group['id']}/posts", headers=h1, json={"content": "Library hours."})).json()["id"]

    assert (await client.put(f"{API}/groups/posts/{first}/bookmark", headers=h2)).status_code == 204
    assert (await client.put(f"{API}/groups/posts/{first}/bookmark", headers=h2)).status_code == 204   # twice is once
    listed = (await client.get(f"{API}/groups/{group['id']}/posts", headers=h2)).json()
    assert {p["id"]: p["bookmarked"] for p in listed} == {first: True, second: False}
    saved = (await client.get(f"{API}/groups/{group['id']}/posts", headers=h2, params={"saved": "true"})).json()
    assert [p["id"] for p in saved] == [first] and saved[0]["bookmarked"] is True
    # Another member's saved list is their own.
    assert (await client.get(f"{API}/groups/{group['id']}/posts", headers=h1, params={"saved": "true"})).json() == []

    assert (await client.delete(f"{API}/groups/posts/{first}/bookmark", headers=h2)).status_code == 204
    assert (await client.get(f"{API}/groups/{group['id']}/posts", headers=h2, params={"saved": "true"})).json() == []
    outsider, _ = await _user(client, "Save Firm C", "saveout@firmc.co", strong_password)
    assert (await client.put(f"{API}/groups/posts/{first}/bookmark", headers=outsider)).status_code in (403, 404)


async def test_group_post_is_reposted_inside_the_group_only(client: AsyncClient, strong_password: str) -> None:
    """Repost on a group post (owner, 31 Dec 2026): the repost is a post in the same group quoting the
    original; nothing reaches the home feed, and someone outside the group cannot do it."""
    h1, _ = await _user(client, "Share Firm A", "shareposter@firma.co", strong_password)
    h2, me2 = await _user(client, "Share Firm B", "sharer@firmb.co", strong_password)
    h3, _ = await _user(client, "Share Firm C", "sharethird@firmc.co", strong_password)
    group = await _create_group(client, h1)
    for h in (h2, h3):
        assert (await client.post(f"{API}/groups/{group['id']}/join", headers=h)).status_code in (200, 201)
    original = (await client.post(f"{API}/groups/{group['id']}/posts", headers=h1, json={"content": "Court 4 will not sit on Monday."})).json()

    made = await client.post(f"{API}/groups/posts/{original['id']}/share", headers=h2, json={"content": "Please note, colleagues."})
    assert made.status_code == 201, made.text
    repost = made.json()
    assert repost["group_id"] == group["id"] and repost["author_id"] == me2["id"] and repost["content"] == "Please note, colleagues."
    assert repost["shared_from_id"] == original["id"] and repost["shared_content"] == "Court 4 will not sit on Monday."
    assert repost["shared_author_name"] == original["author_name"] and repost["shared_created_at"]

    posts = (await client.get(f"{API}/groups/{group['id']}/posts", headers=h3)).json()
    assert {p["id"] for p in posts} == {repost["id"], original["id"]}   # a post in the group, like any other
    assert next(p for p in posts if p["id"] == original["id"])["share_count"] == 1
    assert (await client.get(f"{API}/groups/{group['id']}", headers=h3)).json()["post_count"] == 2

    # A repost of the repost quotes the original and credits it; no words of one's own are needed.
    again = await client.post(f"{API}/groups/posts/{repost['id']}/share", headers=h3, json={})
    assert again.status_code == 201, again.text
    assert again.json()["shared_from_id"] == original["id"] and again.json()["content"] == ""
    posts = (await client.get(f"{API}/groups/{group['id']}/posts", headers=h1)).json()
    assert next(p for p in posts if p["id"] == original["id"])["share_count"] == 2

    # It stays in the group: not on anyone's home feed, and not for someone outside the group.
    for h in (h1, h2, h3):
        feed = (await client.get(f"{API}/network/feed", headers=h)).json()
        assert all("Court 4" not in (p.get("content") or "") + (p.get("shared_content") or "") for p in feed)
    outsider, _ = await _user(client, "Share Firm D", "shareout@firmd.co", strong_password)
    assert (await client.post(f"{API}/groups/posts/{original['id']}/share", headers=outsider, json={})).status_code in (403, 404)

    # A repost taken down is no longer counted on the original.
    assert (await client.delete(f"{API}/groups/posts/{again.json()['id']}", headers=h3)).status_code == 204
    posts = (await client.get(f"{API}/groups/{group['id']}/posts", headers=h1)).json()
    assert next(p for p in posts if p["id"] == original["id"])["share_count"] == 1
    again = await client.post(f"{API}/groups/posts/{original['id']}/share", headers=h3, json={})
    assert again.status_code == 201, again.text

    # The original is deleted: the reposts keep their copy.
    assert (await client.delete(f"{API}/groups/posts/{original['id']}", headers=h1)).status_code == 204
    posts = (await client.get(f"{API}/groups/{group['id']}/posts", headers=h2)).json()
    assert len(posts) == 2 and all(p["shared_content"] == "Court 4 will not sit on Monday." for p in posts)


async def test_group_feed_pages_do_not_repeat_or_stop_short(client: AsyncClient, strong_password: str) -> None:
    """More on scroll (31 Dec 2026): pages of a group's feed never overlap, and a blocked member's posts are
    left out before the page is cut, so a full page still means "there may be more"."""
    h1, _ = await _user(client, "Paging Firm A", "pageowner@firma.co", strong_password)
    h2, me2 = await _user(client, "Paging Firm B", "pagenoisy@firmb.co", strong_password)
    group = await _create_group(client, h1)
    assert (await client.post(f"{API}/groups/{group['id']}/join", headers=h2)).status_code in (200, 201)
    for n in range(5):
        assert (await client.post(f"{API}/groups/{group['id']}/posts", headers=h1, json={"content": f"Notice {n}"})).status_code == 201
    for n in range(2):
        assert (await client.post(f"{API}/groups/{group['id']}/posts", headers=h2, json={"content": f"Noise {n}"})).status_code == 201

    async def page(n: int, size: int = 3) -> list[dict]:
        return (await client.get(f"{API}/groups/{group['id']}/posts", headers=h1, params={"page": n, "size": size})).json()

    seen = [p["id"] for n in (1, 2, 3) for p in await page(n)]
    assert len(seen) == 7 and len(set(seen)) == 7
    assert await page(4) == []

    assert (await client.put(f"{API}/network/block/{me2['id']}", headers=h1)).status_code == 204
    first = await page(1)
    assert len(first) == 3 and all(p["content"].startswith("Notice") for p in first)   # a full page, not a short one
    assert [p["content"][:6] for n in (1, 2) for p in await page(n)] == ["Notice"] * 5
