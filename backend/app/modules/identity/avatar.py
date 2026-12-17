"""Profile photo (17 Dec 2026: no member had one because nothing let them add one).

The photo is a JPEG or PNG the app has already re-drawn as a square; the server strips
metadata (`network.media.prepare_post_image`), scans it, stores it under an unguessable
key and serves it without sign-in at ``GET /auth/avatar/{id}.{ext}`` (an ``<img>`` cannot
send the bearer token). The absolute URL is written everywhere the member's face shows:
the account, the directory identity, and the denormalised author/member/sender columns
on posts, comments, group memberships and conversations.
"""

from __future__ import annotations

import re
import uuid

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.core.storage import Storage
from app.modules.identity.models import User

MAX_AVATAR_BYTES = 2 * 1024 * 1024
_FILE = re.compile(r"^([0-9a-f]{32})\.(jpg|png)$")
_CONTENT_TYPES = {"jpg": "image/jpeg", "png": "image/png"}


def storage_key(file: str) -> str:
    return f"avatars/{file}"


def public_url(file: str) -> str:
    from app.modules.notifications.announcements import base_url

    return f"{base_url()}/api/v1/auth/avatar/{file}"


def parse_file(file: str) -> tuple[str, str]:
    """(storage key, content type) for a served file name, or NotFoundError."""
    m = _FILE.match(file)
    if m is None:
        raise NotFoundError("Photo not found.")
    return storage_key(file), _CONTENT_TYPES[m.group(2)]


def _file_of(url: str | None) -> str | None:
    if not url:
        return None
    tail = url.rsplit("/", 1)[-1]
    return tail if _FILE.match(tail) else None


async def _write_everywhere(session: AsyncSession, user: User, url: str | None) -> None:
    from app.modules.groups.models import GroupPostComment, GroupMembership, GroupPost
    from app.modules.messaging.models import ConversationParticipant, Message
    from app.modules.network.models import Comment, NetworkIdentity, Post

    user.avatar_url = url
    await session.execute(update(NetworkIdentity).where(NetworkIdentity.user_id == user.id).values(avatar_url=url))
    await session.execute(update(Post).where(Post.author_id == user.id).values(author_avatar_url=url))
    mine = select(Post.id).where(Post.author_id == user.id)
    await session.execute(update(Post).where(Post.shared_from_id.in_(mine)).values(shared_author_avatar_url=url))
    await session.execute(update(Comment).where(Comment.author_id == user.id).values(author_avatar_url=url))
    await session.execute(update(GroupMembership).where(GroupMembership.user_id == user.id).values(member_avatar_url=url))
    await session.execute(update(GroupPost).where(GroupPost.author_id == user.id).values(author_avatar_url=url))
    await session.execute(update(GroupPostComment).where(GroupPostComment.author_id == user.id).values(author_avatar_url=url))
    await session.execute(update(ConversationParticipant).where(ConversationParticipant.user_id == user.id)
                          .values(participant_avatar_url=url))
    await session.execute(update(Message).where(Message.sender_id == user.id).values(sender_avatar_url=url))
    await session.flush()


async def set_avatar(session: AsyncSession, user: User, data: bytes, storage: Storage) -> str:
    """Store the photo and point every denormalised avatar column at it. Returns the URL."""
    from app.core.malware import scan_upload
    from app.modules.network.media import ImageRejected, prepare_post_image

    if len(data) > MAX_AVATAR_BYTES:
        raise ImageRejected("Upload a JPEG or PNG photo (up to 2 MB).")
    cleaned, kind, _w, _h = prepare_post_image(data)
    await scan_upload(cleaned)
    file = f"{uuid.uuid4().hex}.{'png' if kind == 'image/png' else 'jpg'}"
    await storage.put(storage_key(file), cleaned, kind)
    previous = _file_of(user.avatar_url)
    url = public_url(file)
    await _write_everywhere(session, user, url)
    if previous:
        await storage.delete(storage_key(previous))
    return url


async def clear_avatar(session: AsyncSession, user: User, storage: Storage) -> None:
    previous = _file_of(user.avatar_url)
    await _write_everywhere(session, user, None)
    if previous:
        await storage.delete(storage_key(previous))
