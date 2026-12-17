"""Profile photo: upload, served without sign-in, written to every denormalised avatar column, removable."""

import struct
import zlib

from sqlalchemy import select

from app.modules.network.models import Comment, NetworkIdentity, Post

API = "/api/v1"


def _png() -> bytes:
    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    ihdr = struct.pack(">IIBBBBB", 2, 2, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"tEXt", b"Location\x00Delhi")
            + chunk(b"IDAT", zlib.compress(b"\x00" * 14)) + chunk(b"IEND", b""))


async def _member(client, password, email):
    r = await client.post(f"{API}/auth/register", json={
        "full_name": "Photo Advocate", "practice_type": "individual", "password": password,
        "accept_terms": True, "email": email, "professional_role": "advocate"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def test_photo_upload_shows_everywhere_and_can_be_removed(client, session_factory, strong_password):
    me = await _member(client, strong_password, "photo@example.net")
    assert (await client.get(f"{API}/auth/me", headers=me)).json()["avatar_url"] is None
    post = await client.post(f"{API}/network/posts", headers=me, json={"content": "Before the photo"})
    assert post.status_code == 201, post.text
    comment = await client.post(f"{API}/network/posts/{post.json()['id']}/comments", headers=me, json={"body": "and a comment"})
    assert comment.status_code == 201, comment.text

    # Not a photo → refused with the friendly message.
    bad = await client.put(f"{API}/auth/me/avatar", headers=me, files={"file": ("x.gif", b"GIF89a....", "image/gif")})
    assert bad.status_code == 422 and "JPEG or PNG" in bad.text

    r = await client.put(f"{API}/auth/me/avatar", headers=me, files={"file": ("me.png", _png(), "image/png")})
    assert r.status_code == 200, r.text
    url = r.json()["avatar_url"]
    assert url and url.endswith(".png") and "/api/v1/auth/avatar/" in url
    assert (await client.get(f"{API}/auth/me", headers=me)).json()["avatar_url"] == url

    # Served without sign-in, metadata gone, long cache.
    served = await client.get(url[url.index("/api/v1"):])
    assert served.status_code == 200 and served.headers["content-type"] == "image/png"
    assert b"Location" not in served.content and served.headers["cache-control"].startswith("public")
    assert (await client.get(f"{API}/auth/avatar/not-a-real-file.png")).status_code == 404
    assert (await client.get(f"{API}/auth/avatar/../../etc/passwd")).status_code in (404, 422)

    async with session_factory() as s:
        identity = await s.scalar(select(NetworkIdentity).where(NetworkIdentity.display_name == "Photo Advocate"))
        assert identity.avatar_url == url
        assert (await s.scalar(select(Post.author_avatar_url).where(Post.content == "Before the photo"))) == url
        assert (await s.scalar(select(Comment.author_avatar_url).where(Comment.body == "and a comment"))) == url
    # The directory and the feed carry it too.
    feed = (await client.get(f"{API}/network/feed", headers=me)).json()
    assert any(item.get("post", item).get("author_avatar_url") == url for item in feed)

    # A second photo replaces the first; the first file is gone.
    r2 = await client.put(f"{API}/auth/me/avatar", headers=me, files={"file": ("me2.png", _png(), "image/png")})
    url2 = r2.json()["avatar_url"]
    assert url2 != url
    assert (await client.get(url[url.index("/api/v1"):])).status_code == 404
    assert (await client.get(url2[url2.index("/api/v1"):])).status_code == 200

    r3 = await client.delete(f"{API}/auth/me/avatar", headers=me)
    assert r3.status_code == 200 and r3.json()["avatar_url"] is None
    assert (await client.get(url2[url2.index("/api/v1"):])).status_code == 404
    async with session_factory() as s:
        assert (await s.scalar(select(Post.author_avatar_url).where(Post.content == "Before the photo"))) is None
