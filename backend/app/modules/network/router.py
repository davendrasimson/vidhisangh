"""Professional network HTTP endpoints: feed, posts, reactions, comments,
connections, follows and the people directory."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from sqlalchemy import select

from app.core.deps import AuthSessionDep, CurrentUserDep, TenantSessionDep, require_permission, require_verified_contact
from app.core.storage import Storage, get_storage
from app.core.exceptions import TenantError
from app.core.link_preview import fetch_link_preview
from app.core.pagination import PageParams, page_params
from app.modules.identity.models import User
from app.modules.network.models import ConnectionStatus, ReactionType
from app.modules.network.schemas import (
    DailyRead,
    IdentityRead,
    IncomingRequestRead,
    PostImageRead,
    CommentCreate,
    CommentRead,
    ConnectionRead,
    ConnectionRequestCreate,
    DirectoryPerson,
    FeedItem,
    LinkPreviewRead,
    MentionRead,
    MyIdentityRead,
    PostCreate,
    PostRead,
    PostReportCreate,
    PostReportRead,
    PublicProfile,
    ReactionCreate,
    ShareCreate,
    TrendingTag,
    PublicPageRead,
    PublicPageUpdate,
    VisibilityUpdate,
)
from app.modules.network.schemas import AcceptLinkRead, ConnectionWithPerson, HomeNetworkRead
from app.modules.network import connection_mail
from app.modules.network.service import NetworkService
from app.core.ratelimit import RateLimiter
from app.modules.notifications.whatsapp_updates import first_name
from app.modules.support.service import SupportService

router = APIRouter(prefix="/network", tags=["Professional Network"])

Pagination = Annotated[PageParams, Depends(page_params)]


def _svc(current: CurrentUserDep, session: TenantSessionDep) -> NetworkService:
    if current.tenant_id is None:
        raise TenantError("No tenant is associated with this session.")
    return NetworkService(session, current.id, current.tenant_id)


def _mention_reads(mentions) -> list[MentionRead]:  # noqa: ANN001
    return [
        MentionRead(user_id=m.mentioned_user_id, name=m.mentioned_name) for m in mentions
    ]


def _feed_items(posts, my_reactions, my_bookmarks, mentions_map, shared_images=None, extras=None) -> list[FeedItem]:  # noqa: ANN001
    items: list[FeedItem] = []
    for post in posts:
        item = FeedItem.model_validate(post)
        if extras is not None:
            author = extras.authors.get(post.author_id)
            if author is not None:
                item.author_verified, item.author_profile, item.author_relation = author.verified, author.profile, author.relation
            item.reaction_types = [ReactionType(kind) for kind in extras.reaction_types.get(post.id, [])]
        if post.shared_from_id and shared_images:
            item.shared_images = [PostImageRead.model_validate(i) for i in shared_images.get(post.shared_from_id, [])]
        reaction = my_reactions.get(post.id)
        item.my_reaction = ReactionType(reaction.reaction) if reaction else None
        item.bookmarked = post.id in my_bookmarks
        item.mentions = _mention_reads(mentions_map.get(post.id, []))
        items.append(item)
    return items


# ─── Link preview (unfurl) ──────────────────────────────────────────
try:  # per-user bucket published by core.ratelimit (audit A-4)
    from app.core.ratelimit import link_preview_rate_limit as _link_preview_rate_limit
except ImportError:  # pragma: no cover - only if the limiter is renamed
    async def _link_preview_rate_limit() -> None:  # type: ignore[misc]
        return None

@router.get(
    "/link-preview",
    dependencies=[require_permission("post:create")],
    response_model=LinkPreviewRead,
    summary="Resolve a URL's Open Graph preview",
)
async def link_preview(
    current: CurrentUserDep,
    url: Annotated[str, Query(min_length=7, max_length=1000)],
    _: Annotated[None, Depends(_link_preview_rate_limit)],
) -> LinkPreviewRead:
    # Requires post:create (only composers need unfurls) so the endpoint is not a
    # general-purpose fetch proxy; the fetcher pins IPs and re-checks each redirect.
    preview = await fetch_link_preview(url)
    if preview is None or preview.is_empty():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="No preview available for this URL."
        )
    return LinkPreviewRead(
        url=preview.url,
        title=preview.title,
        description=preview.description,
        image=preview.image,
        site_name=preview.site_name,
    )


# ─── Feed & posts ───────────────────────────────────────────────────
@router.get("/feed", dependencies=[require_permission("post:read")], response_model=list[FeedItem], summary="Personalised feed")
async def get_feed(
    page: Pagination, current: CurrentUserDep, session: TenantSessionDep
) -> list[FeedItem]:
    return _feed_items(*await _svc(current, session).feed(page.limit, page.offset))


@router.get(
    "/daily", dependencies=[require_permission("post:read")], response_model=DailyRead,
    summary="Today's section, Supreme Court judgment and legal news (home screen)",
)
async def daily(session: TenantSessionDep) -> DailyRead:
    from app.modules.network.official import daily_cards
    return DailyRead.model_validate(await daily_cards(session))


@router.get(
    "/bookmarks",
    dependencies=[require_permission("post:read")], response_model=list[FeedItem], summary="Posts you have saved"
)
async def get_bookmarks(
    page: Pagination, current: CurrentUserDep, session: TenantSessionDep
) -> list[FeedItem]:
    return _feed_items(*await _svc(current, session).list_bookmarks(page.limit, page.offset))


@router.get(
    "/mentions",
    dependencies=[require_permission("post:read")], response_model=list[FeedItem], summary="Posts that mention you"
)
async def get_mentions(
    page: Pagination, current: CurrentUserDep, session: TenantSessionDep
) -> list[FeedItem]:
    return _feed_items(*await _svc(current, session).list_mentions(page.limit, page.offset))


@router.get(
    "/trending",
    dependencies=[require_permission("post:read")], response_model=list[TrendingTag], summary="Trending hashtags"
)
async def trending(
    current: CurrentUserDep,
    session: TenantSessionDep,
    limit: Annotated[int, Query(ge=1, le=25)] = 10,
) -> list[TrendingTag]:
    pairs = await _svc(current, session).trending(limit)
    return [TrendingTag(tag=tag, count=count) for tag, count in pairs]


@router.post(
    "/posts",
    dependencies=[Depends(require_verified_contact), require_permission("post:create")],
    response_model=PostRead,
    status_code=status.HTTP_201_CREATED,
    summary="Publish a post",
)
async def create_post(
    data: PostCreate, current: CurrentUserDep, session: TenantSessionDep
) -> PostRead:
    svc = _svc(current, session)
    post = await svc.create_post(data)
    read = PostRead.model_validate(post)
    read.mentions = _mention_reads(await svc.mentions_of(post.id))
    return read


@router.post(
    "/post-images",
    dependencies=[Depends(require_verified_contact), require_permission("post:create")],
    response_model=PostImageRead,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a photo for a post (JPEG or PNG, up to 5 MB; metadata removed)",
)
async def upload_post_image(
    current: CurrentUserDep,
    session: TenantSessionDep,
    storage: Annotated[Storage, Depends(get_storage)],
    file: Annotated[UploadFile, File()],
) -> PostImageRead:
    from app.core.uploads import UploadTooLargeError, read_limited
    from app.modules.network.media import MAX_IMAGE_BYTES, ImageRejected

    try:
        data = await read_limited(file, MAX_IMAGE_BYTES)
    except UploadTooLargeError as exc:
        raise ImageRejected() from exc
    image = await _svc(current, session).upload_image(data, storage)
    return PostImageRead.model_validate(image)


@router.get("/post-images/{image_id}", summary="A post's photo (public once its post is published)")
async def get_post_image(
    image_id: uuid.UUID,
    session: AuthSessionDep,
    storage: Annotated[Storage, Depends(get_storage)],
) -> Response:
    # No sign-in: an <img> cannot send the in-memory access token. The id is a
    # random UUID and only images on a live (not deleted) post are served.
    from sqlalchemy import or_

    from app.modules.groups.models import GroupPost
    from app.modules.network.models import Post, PostImage

    # Served while attached to a live feed post or a live group post.
    live_post = select(Post.id).where(Post.deleted_at.is_(None))
    live_group_post = select(GroupPost.id).where(GroupPost.deleted_at.is_(None))
    row = (await session.execute(
        select(PostImage.storage_key, PostImage.content_type)
        .where(PostImage.id == image_id, PostImage.deleted_at.is_(None),
               or_(PostImage.post_id.in_(live_post), PostImage.group_post_id.in_(live_group_post)))
    )).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Image not found.")
    data = await storage.get(row.storage_key)
    return Response(content=data, media_type=row.content_type, headers={
        "Cache-Control": "public, max-age=31536000, immutable",
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'; sandbox",
    })


@router.get("/posts/{post_id}", dependencies=[require_permission("post:read")], response_model=PostRead, summary="Get a post")
async def get_post(
    post_id: uuid.UUID, current: CurrentUserDep, session: TenantSessionDep
) -> PostRead:
    svc = _svc(current, session)
    post = await svc.get_post(post_id)
    read = PostRead.model_validate(post)
    read.mentions = _mention_reads(await svc.mentions_of(post.id))
    return read


@router.post(
    "/posts/{post_id}/share",
    dependencies=[Depends(require_verified_contact), require_permission("post:create")],
    response_model=FeedItem,
    status_code=status.HTTP_201_CREATED,
    summary="Repost a post to your feed",
)
async def share_post(
    post_id: uuid.UUID,
    data: ShareCreate,
    current: CurrentUserDep,
    session: TenantSessionDep,
) -> FeedItem:
    post = await _svc(current, session).share(post_id, data)
    return FeedItem.model_validate(post)


@router.delete(
    "/posts/{post_id}",
    dependencies=[require_permission("post:delete")],
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete your post",
)
async def delete_post(
    post_id: uuid.UUID, current: CurrentUserDep, session: TenantSessionDep
) -> Response:
    await _svc(current, session).delete_post(post_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/posts/{post_id}/report",
    dependencies=[require_permission("post:read")],
    response_model=PostReportRead,
    status_code=status.HTTP_201_CREATED,
    summary="Report a post to the Grievance Cell",
)
async def report_post(
    post_id: uuid.UUID,
    data: PostReportCreate,
    current: CurrentUserDep,
    session: TenantSessionDep,
) -> PostReportRead:
    svc = _svc(current, session)
    post = await svc.get_post(post_id)
    if post.author_id == current.id:
        raise HTTPException(status_code=400, detail="You cannot report your own post.")
    user = await session.scalar(select(User).where(User.id == current.id))
    if user is None or current.tenant_id is None:
        raise HTTPException(status_code=404, detail="Account not found.")
    ticket = await SupportService(session, current.id, current.tenant_id).report_post(
        post,
        name=user.full_name,
        email=user.email,
        category=data.category,
        reason=data.reason,
    )
    return PostReportRead(ticket_number=ticket.ticket_number, status=str(ticket.status))


@router.get(
    "/users/{user_id}/posts",
    dependencies=[require_permission("post:read")],
    response_model=list[PostRead],
    summary="Posts by a user",
)
async def user_posts(
    user_id: uuid.UUID, page: Pagination, current: CurrentUserDep, session: TenantSessionDep
) -> list[PostRead]:
    posts = await _svc(current, session).author_posts(user_id, page.limit, page.offset)
    return [PostRead.model_validate(p) for p in posts]


# ─── Reactions ──────────────────────────────────────────────────────
@router.put("/posts/{post_id}/reaction", dependencies=[require_permission("post:create")], status_code=204, summary="React to a post")
async def react(
    post_id: uuid.UUID,
    data: ReactionCreate,
    current: CurrentUserDep,
    session: TenantSessionDep,
) -> Response:
    await _svc(current, session).react(post_id, data)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/posts/{post_id}/reaction", dependencies=[require_permission("post:create")], status_code=204, summary="Remove your reaction")
async def unreact(
    post_id: uuid.UUID, current: CurrentUserDep, session: TenantSessionDep
) -> Response:
    await _svc(current, session).unreact(post_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ─── Bookmarks ──────────────────────────────────────────────────────
@router.put("/posts/{post_id}/bookmark", dependencies=[require_permission("post:read")], status_code=204, summary="Save a post")
async def bookmark(
    post_id: uuid.UUID, current: CurrentUserDep, session: TenantSessionDep
) -> Response:
    await _svc(current, session).bookmark(post_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/posts/{post_id}/bookmark", dependencies=[require_permission("post:read")], status_code=204, summary="Unsave a post")
async def unbookmark(
    post_id: uuid.UUID, current: CurrentUserDep, session: TenantSessionDep
) -> Response:
    await _svc(current, session).unbookmark(post_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ─── Comments ───────────────────────────────────────────────────────
@router.post(
    "/posts/{post_id}/comments",
    dependencies=[Depends(require_verified_contact), require_permission("post:create")],
    response_model=CommentRead,
    status_code=status.HTTP_201_CREATED,
    summary="Comment on a post",
)
async def add_comment(
    post_id: uuid.UUID,
    data: CommentCreate,
    current: CurrentUserDep,
    session: TenantSessionDep,
) -> CommentRead:
    comment = await _svc(current, session).add_comment(post_id, data)
    return CommentRead.model_validate(comment)


@router.get(
    "/posts/{post_id}/comments",
    dependencies=[require_permission("post:read")],
    response_model=list[CommentRead],
    summary="List comments on a post",
)
async def list_comments(
    post_id: uuid.UUID, current: CurrentUserDep, session: TenantSessionDep
) -> list[CommentRead]:
    comments = await _svc(current, session).list_comments(post_id)
    return [CommentRead.model_validate(c) for c in comments]


@router.delete("/comments/{comment_id}", dependencies=[require_permission("post:delete")], status_code=204, summary="Delete your comment")
async def delete_comment(
    comment_id: uuid.UUID, current: CurrentUserDep, session: TenantSessionDep
) -> Response:
    await _svc(current, session).delete_comment(comment_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ─── Connections ────────────────────────────────────────────────────
@router.post(
    "/connections/{user_id}",
    dependencies=[Depends(require_verified_contact), require_permission("connection:create")],
    response_model=ConnectionRead,
    status_code=status.HTTP_201_CREATED,
    summary="Send a connection request",
)
async def request_connection(
    user_id: uuid.UUID,
    data: ConnectionRequestCreate,
    current: CurrentUserDep,
    session: TenantSessionDep,
) -> ConnectionRead:
    connection = await _svc(current, session).request_connection(user_id, data)
    return ConnectionRead.model_validate(connection)


@router.post(
    "/connections/{connection_id}/accept",
    dependencies=[require_permission("connection:create")],
    response_model=ConnectionRead,
    summary="Accept a connection request",
)
async def accept_connection(
    connection_id: uuid.UUID, current: CurrentUserDep, session: TenantSessionDep
) -> ConnectionRead:
    connection = await _svc(current, session).respond_connection(connection_id, accept=True)
    return ConnectionRead.model_validate(connection)


@router.post(
    "/connections/{connection_id}/decline",
    dependencies=[require_permission("connection:create")],
    response_model=ConnectionRead,
    summary="Decline a connection request",
)
async def decline_connection(
    connection_id: uuid.UUID, current: CurrentUserDep, session: TenantSessionDep
) -> ConnectionRead:
    connection = await _svc(current, session).respond_connection(connection_id, accept=False)
    return ConnectionRead.model_validate(connection)


@router.get(
    "/connections",
    dependencies=[require_permission("connection:read")],
    response_model=list[ConnectionRead],
    summary="List my connections (optionally by status)",
)
async def list_connections(
    current: CurrentUserDep,
    session: TenantSessionDep,
    status_filter: Annotated[ConnectionStatus | None, Query(alias="status")] = None,
) -> list[ConnectionRead]:
    connections = await _svc(current, session).list_connections(status_filter)
    return [ConnectionRead.model_validate(c) for c in connections]


# The emailed Accept link: /connect/<token> on the website. GET shows who is asking; only the
# POST accepts (mail scanners follow GET links). The token is the authorisation, so no sign-in:
# the recipient taps Accept in their mail app and is connected.
_accept_limit = RateLimiter(times=20, window_seconds=60, scope="connect-accept", fail_closed=False)


def _accept_view(view: connection_mail.TokenView) -> AcceptLinkRead:
    c = view.connection
    name = view.requester.display_name if view.requester else "A member"
    return AcceptLinkRead(
        status=c.status, requester=IdentityRead.model_validate(view.requester) if view.requester else None,
        requester_name=name, message=c.message,
        addressee_first_name=first_name(view.addressee.full_name if view.addressee else None, "en"),
        sent_at=c.created_at,
    )


@router.get("/connect/{token}", response_model=AcceptLinkRead, dependencies=[Depends(_accept_limit)],
            summary="The connection request behind an emailed Accept link")
async def accept_link_view(token: str, session: AuthSessionDep) -> AcceptLinkRead:
    return _accept_view(await connection_mail.by_token(session, token))


@router.post("/connect/{token}/accept", response_model=AcceptLinkRead, dependencies=[Depends(_accept_limit)],
             summary="Accept a connection request from its emailed link")
async def accept_link(token: str, session: AuthSessionDep) -> AcceptLinkRead:
    return _accept_view(await connection_mail.accept_by_token(session, token))


@router.get(
    "/connections/requests",
    dependencies=[require_permission("connection:read")],
    response_model=list[IncomingRequestRead],
    summary="Incoming pending connection requests, with who sent them",
)
async def incoming_requests(
    current: CurrentUserDep, session: TenantSessionDep
) -> list[IncomingRequestRead]:
    svc = _svc(current, session)
    connections = await svc.incoming_requests()
    people = await svc.identities.get_many([c.requester_id for c in connections])
    return [
        IncomingRequestRead.model_validate(c, from_attributes=True).model_copy(
            update={"requester": IdentityRead.model_validate(people[c.requester_id]) if c.requester_id in people else None})
        for c in connections
    ]


@router.get(
    "/connections/people",
    dependencies=[require_permission("connection:read")],
    response_model=list[ConnectionWithPerson],
    summary="My connections, or the requests I sent, with the other member's card",
)
async def connections_with_people(
    current: CurrentUserDep,
    session: TenantSessionDep,
    status_filter: Annotated[ConnectionStatus, Query(alias="status")] = ConnectionStatus.ACCEPTED,
) -> list[ConnectionWithPerson]:
    """The "My network" card (owner, 20 Dec 2026: "I can't see my network"). ``accepted`` lists my
    connections; ``pending`` lists only the requests *I* sent (incoming ones come from ``/requests``).
    Members who have left the network are skipped."""
    svc = _svc(current, session)
    rows = await svc.list_connections(status_filter)
    if status_filter == ConnectionStatus.PENDING:
        rows = [c for c in rows if c.requester_id == current.id]
    other = {c.id: (c.addressee_id if c.requester_id == current.id else c.requester_id) for c in rows}
    people = await svc.identities.get_many(list(other.values()))
    return [
        ConnectionWithPerson(connection=ConnectionRead.model_validate(c), person=IdentityRead.model_validate(people[other[c.id]]))
        for c in rows if other[c.id] in people
    ]


# ─── Follows ────────────────────────────────────────────────────────
@router.put("/follow/{user_id}", dependencies=[Depends(require_verified_contact), require_permission("connection:create")], status_code=204, summary="Follow a user")
async def follow(
    user_id: uuid.UUID, current: CurrentUserDep, session: TenantSessionDep
) -> Response:
    await _svc(current, session).follow(user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/follow/{user_id}", dependencies=[require_permission("connection:create")], status_code=204, summary="Unfollow a user")
async def unfollow(
    user_id: uuid.UUID, current: CurrentUserDep, session: TenantSessionDep
) -> Response:
    await _svc(current, session).unfollow(user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ─── Directory ──────────────────────────────────────────────────────
@router.get(
    "/directory",
    dependencies=[require_permission("profile:read")],
    response_model=list[DirectoryPerson],
    summary="Discover people to connect with",
)
async def directory(
    page: Pagination, current: CurrentUserDep, session: TenantSessionDep
) -> list[DirectoryPerson]:
    people = await _svc(current, session).directory(page.limit, page.offset)
    result: list[DirectoryPerson] = []
    for identity, conn_status, following in people:
        person = DirectoryPerson.model_validate(identity)
        person.connection_status = conn_status
        person.is_following = following
        result.append(person)
    return result


def _people(rows) -> list[DirectoryPerson]:  # noqa: ANN001
    out = []
    for identity, conn_status, following in rows:
        person = DirectoryPerson.model_validate(identity)
        person.connection_status = conn_status
        person.is_following = following
        out.append(person)
    return out


@router.get(
    "/home",
    dependencies=[require_permission("profile:read")],
    response_model=HomeNetworkRead,
    summary="Home: fraternity numbers, colleagues in my city, newest members",
)
async def home(current: CurrentUserDep, session: TenantSessionDep) -> HomeNetworkRead:
    data = await _svc(current, session).home()
    return HomeNetworkRead(**{**data, "nearby": _people(data["nearby"]), "recent": _people(data["recent"])})


@router.get(
    "/people/{user_id}",
    dependencies=[require_permission("profile:read")],
    response_model=PublicProfile,
    summary="A person's public profile (cross-tenant)",
)
async def person(
    user_id: uuid.UUID, current: CurrentUserDep, session: TenantSessionDep
) -> PublicProfile:
    svc = _svc(current, session)
    identity, conn_status, following = await svc.public_profile(user_id)
    profile = PublicProfile.model_validate(identity)
    profile.connection_status = conn_status
    profile.is_following = following
    profile.is_self = user_id == current.id
    profile.is_blocked = await svc.is_blocked(user_id)
    return profile


# ── Blocking (22 Nov 2026; App Store guideline 1.2) ──────────────────
@router.put("/block/{user_id}", dependencies=[require_permission("profile:read")], status_code=204,
            summary="Block a member: their posts, comments and profile disappear for you, and they cannot contact you")
async def block_member(user_id: uuid.UUID, current: CurrentUserDep, session: TenantSessionDep) -> Response:
    await _svc(current, session).block(user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/block/{user_id}", dependencies=[require_permission("profile:read")], status_code=204, summary="Unblock a member")
async def unblock_member(user_id: uuid.UUID, current: CurrentUserDep, session: TenantSessionDep) -> Response:
    await _svc(current, session).unblock(user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/blocks", dependencies=[require_permission("profile:read")], response_model=list[DirectoryPerson],
            summary="Members I have blocked")
async def blocked_members(current: CurrentUserDep, session: TenantSessionDep) -> list[DirectoryPerson]:
    return [DirectoryPerson.model_validate(i) for i in await _svc(current, session).blocked_people()]


@router.get(
    "/me/identity",
    dependencies=[require_permission("profile:read")],
    response_model=MyIdentityRead,
    summary="Sync & get my directory identity",
)
async def my_identity(
    current: CurrentUserDep, session: TenantSessionDep
) -> MyIdentityRead:
    identity = await _svc(current, session).ensure_my_identity()
    return MyIdentityRead.model_validate(identity)


# ─── Directory opt-in / opt-out (audit P-10) ────────────────────────
# Deliberately unguarded beyond authentication: every user may always control
# whether they appear in the directory, whatever their role.
@router.get("/me/visibility", response_model=MyIdentityRead, summary="My directory listing and audience")
async def get_visibility(current: CurrentUserDep, session: TenantSessionDep) -> MyIdentityRead:
    return MyIdentityRead.model_validate(await _svc(current, session).ensure_my_identity())


@router.patch(
    "/me/visibility",
    response_model=MyIdentityRead,
    summary="Opt in to / out of the people directory; choose who may see me",
)
async def set_visibility(
    data: VisibilityUpdate, current: CurrentUserDep, session: TenantSessionDep
) -> MyIdentityRead:
    identity = await _svc(current, session).set_discoverable(data.discoverable, data.audience)
    return MyIdentityRead.model_validate(identity)


def _public_page_read(identity) -> "PublicPageRead":
    from app.modules.network.public_profiles import profile_url
    return PublicPageRead(enabled=identity.public_page, handle=identity.public_handle,
                          url=profile_url(identity.public_handle) if identity.public_handle else None)


@router.get("/me/public-page", response_model=PublicPageRead, summary="My public profile page (open web)")
async def get_public_page(current: CurrentUserDep, session: TenantSessionDep) -> PublicPageRead:
    return _public_page_read(await _svc(current, session).ensure_my_identity())


@router.put("/me/public-page", response_model=PublicPageRead, summary="Publish or withdraw my public profile page")
async def put_public_page(data: PublicPageUpdate, current: CurrentUserDep, session: TenantSessionDep) -> PublicPageRead:
    return _public_page_read(await _svc(current, session).set_public_page(data.enabled, data.handle))


@router.delete(
    "/me/directory",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove me from the people directory",
)
async def leave_directory(current: CurrentUserDep, session: TenantSessionDep) -> Response:
    await _svc(current, session).set_discoverable(False)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
