"""Public counsel pages: vidhisangh.com/advocates/<court>/<name>/ (and /sitemap-advocates*.xml).

Plain HTML rendered by the API (nginx proxies `/advocates/`), indexable, no account needed. Each page is
court record: the recorded name, how many published orders and judgments of that court name it as counsel,
and the latest of them. No fees, outcomes, ratings or reviews (Bar Council of India Rule 36). The advocate
can claim the page or have it removed from the page itself.
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import date
from html import escape
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_auth_session
from app.modules.counsel.models import CounselPage, PageStatus
from app.modules.counsel.names import COURTS, court_short
from app.modules.counsel.service import CounselService
from app.modules.network.models import NetworkIdentity
from app.modules.research.models import Judgment
from app.modules.research.public_pages import CSP, CSS_URL, SITE, not_found_page

router = APIRouter(tags=["Public counsel pages"], include_in_schema=False)

JOIN = "/auth/register?utm_source=advocates"
SITEMAP_MIN = 5          # appearances needed to be in the sitemap and indexable
SITEMAP_CHUNK = 20000
LETTER_PAGE = 200
RECENT = 60
LETTERS = "abcdefghijklmnopqrstuvwxyz"

CSS = """
.counts { display: flex; flex-wrap: wrap; gap: .6rem; margin: 1rem 0 0; }
.counts div { padding: .7rem 1rem; border-radius: 14px; background: var(--card); border: 1px solid var(--line); min-width: 8rem; }
.counts b { display: block; font-size: 1.4rem; font-family: 'Source Serif 4', Georgia, serif; }
.counts span { color: var(--muted); font-size: .85rem; }
.claim { margin-top: 1.25rem; padding: 1rem 1.1rem; border-radius: 14px; border: 1px solid color-mix(in srgb, var(--brand) 40%, var(--line)); background: color-mix(in srgb, var(--brand) 7%, var(--card)); }
.claim p { margin: .3rem 0 0; } .claim .actions { margin: .8rem 0 0; }
.claimed { color: var(--brand); font-weight: 700; }
.matters { list-style: none; padding: 0; margin: 1rem 0 0; }
.matters li { padding: .8rem 1rem; margin-bottom: .5rem; background: var(--card); border: 1px solid var(--line); border-radius: 12px; }
.matters li p { margin: .25rem 0 0; color: var(--muted); font-size: .9rem; }
.matters .side { display: inline-block; margin-left: .4rem; padding: 0 .5rem; border-radius: 999px; font-size: .75rem; border: 1px solid var(--line); }
.names { columns: 2; column-gap: 2rem; list-style: none; padding: 0; margin: 1rem 0 0; }
@media (min-width: 760px) { .names { columns: 3; } }
.names li { break-inside: avoid; padding: .25rem 0; } .names small { color: var(--muted); }
.letters { display: flex; flex-wrap: wrap; gap: .35rem; margin-top: 1rem; }
.letters a, .letters span { min-width: 2rem; text-align: center; padding: .35rem .5rem; border-radius: 8px; border: 1px solid var(--line); background: var(--card); text-decoration: none; }
.letters span { color: var(--muted); }
.search { display: flex; gap: .5rem; flex-wrap: wrap; margin-top: 1rem; }
.search input, .search select { padding: .6rem .8rem; border-radius: 10px; border: 1px solid var(--line); font: inherit; min-width: 12rem; flex: 1; }
.search button { padding: .6rem 1.1rem; border-radius: 999px; border: 0; background: var(--brand); color: #fff; font-weight: 700; }
.note { margin-top: 1.5rem; padding: .9rem 1rem; border-radius: 12px; background: var(--card); border: 1px solid var(--line); color: var(--muted); font-size: .9rem; }
.remove { margin-top: 1rem; } .remove summary { cursor: pointer; color: var(--muted); }
.remove form { display: grid; gap: .6rem; margin-top: .6rem; max-width: 28rem; }
.remove label { display: grid; gap: .25rem; font-size: .9rem; }
.remove input, .remove textarea { padding: .5rem .7rem; border-radius: 8px; border: 1px solid var(--line); font: inherit; }
.remove button { justify-self: start; padding: .5rem 1rem; border-radius: 999px; border: 1px solid var(--line); background: var(--card); font-weight: 600; }
.hp { position: absolute; left: -9999px; }
.pager { display: flex; gap: .6rem; margin-top: 1rem; } .pager a { text-decoration: none; }
"""


def _day(d: date | None) -> str:
    return d.strftime("%d/%m/%Y") if d else ""


def _n(n: int) -> str:
    return f"{n:,}"


def _shell(*, title: str, description: str, path: str, body: str, json_ld: dict, status: int = 200,
           index: bool = True, cache: str = "public, max-age=3600") -> HTMLResponse:
    robots = "index, follow" if index and status == 200 else "noindex, follow"
    html = f"""<!doctype html>
<html lang="en-IN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{escape(title[:160])}</title>
<meta name="description" content="{escape(description[:300])}" />
<meta name="robots" content="{robots}" />
<link rel="canonical" href="{SITE}{escape(path)}" />
<meta property="og:type" content="website" />
<meta property="og:site_name" content="VidhiSangh" />
<meta property="og:title" content="{escape(title[:160])}" />
<meta property="og:description" content="{escape(description[:300])}" />
<meta property="og:url" content="{SITE}{escape(path)}" />
<meta property="og:image" content="{SITE}/images/landing/og-feature.png" />
<meta name="theme-color" content="#215dcc" />
<link rel="icon" type="image/svg+xml" href="/favicon.svg" />
<link rel="stylesheet" href="{CSS_URL}" />
<style>{CSS}</style>
<script type="application/ld+json">{json.dumps(json_ld, ensure_ascii=False).replace("</", "<\\/")}</script>
</head>
<body>
<header class="top">
  <a class="brand" href="/"><img src="/brand-mark.svg" alt="" width="30" height="30" /><span>VidhiSangh</span></a>
  <nav><a class="join" href="{JOIN}">Join now</a><a class="signin" href="/auth/login">Sign in</a></nav>
</header>
<main>
{body}
</main>
<footer>
  <p><a href="/advocates/">Advocates by court</a> · <a href="/judgments/">Supreme Court headnotes</a> · <a href="/acts/">Bare Acts</a> · <a href="/courts/">Cause lists</a> · <a href="/">VidhiSangh</a> · <a href="/privacy">Privacy</a> · <a href="/terms">Terms</a></p>
  <p>These pages are compiled from the courts' published orders and judgments. VidhiSangh does not rate, rank or recommend advocates and does not solicit work for anyone (Bar Council of India Rules, Part VI, Chapter II, Section IV, Rule 36).</p>
</footer>
</body>
</html>
"""
    response = HTMLResponse(html, status_code=status)
    response.headers["Content-Security-Policy"] = CSP
    response.headers["Cache-Control"] = cache
    return response


def _cta() -> str:
    return f"""<aside class="cta">
  <div><strong>VidhiSangh is the free network of India's legal fraternity</strong>
  <span>Colleagues from your court, your bar's group, 5.9 million judgments and the Bare Acts, free. Advocates, judges and law students.</span></div>
  <div class="cta-buttons"><a class="primary" href="{JOIN}" rel="nofollow">Join VidhiSangh free</a></div>
</aside>"""


def _title(j: Judgment) -> str:
    return re.sub(r"\s+", " ", j.cause_title or j.case_name).strip()


def _matter_item(j: Judgment, spellings: set[str]) -> str:
    sides = []
    if any(s in (j.petitioner_advocates or []) for s in spellings):
        sides.append("for the petitioner")
    if any(s in (j.respondent_advocates or []) for s in spellings):
        sides.append("for the respondent")
    side = "".join(f'<span class="side">{escape(s)}</span>' for s in sides)
    number = " ".join(str(x) for x in (j.case_type, f"{j.case_number}/{j.case_year}" if j.case_number and j.case_year else j.case_number) if x)
    facts = " · ".join(x for x in (_day(j.judgment_date), number, j.neutral_citation or j.citation or "") if x)
    judges = f'<p>Coram: {escape(j.judge_text.replace(" | ", ", "))}</p>' if j.judge_text else ""
    links = [f'<a href="/app/research/{j.id}" rel="nofollow">Read in the app</a>']
    if j.url:
        links.append(f'<a href="{escape(j.url)}" rel="nofollow noopener" target="_blank">Court\'s PDF</a>')
    return (f'<li><strong>{escape(_title(j))}</strong>{side}<p>{escape(facts)}</p>{judges}'
            f'<p>{" · ".join(links)}</p></li>')


async def _claimant(session: AsyncSession, page: CounselPage) -> NetworkIdentity | None:
    if page.claimed_by_user_id is None:
        return None
    return await session.scalar(select(NetworkIdentity).where(
        NetworkIdentity.user_id == page.claimed_by_user_id, NetworkIdentity.deleted_at.is_(None)))


def _claim_block(page: CounselPage, claimant: NetworkIdentity | None, invite: str | None) -> str:
    if claimant is None and page.claimed_by_user_id is not None:
        return ('<section class="claim"><p class="claimed">✓ Claimed by a member of VidhiSangh.</p>'
                '<p>The member confirms this record is theirs.</p></section>')
    if claimant is not None:
        if claimant.public_page and claimant.public_handle:
            link = f'<a href="/in/{escape(claimant.public_handle)}/">{escape(claimant.display_name)}</a>'
        else:
            link = f'<a href="/app/people/{claimant.user_id}" rel="nofollow">{escape(claimant.display_name)}</a>'
        return (f'<section class="claim"><p class="claimed">✓ Claimed by {link}, a member of VidhiSangh.</p>'
                f'<p>The member confirms this record is theirs. Connect with them on VidhiSangh.</p>'
                f'<p class="actions"><a class="primary" href="/app/people/{claimant.user_id}" rel="nofollow">Connect on VidhiSangh</a></p></section>')
    inv = f"&invite={quote(invite)}" if invite else ""
    register = f"/auth/register?claim={page.id}&utm_source=advocate_page{inv}"
    login = "/auth/login?returnUrl=" + quote(f"/app/profile?claim={page.id}", safe="")
    return (f'<section class="claim"><strong>Is this you?</strong>'
            f'<p>Claim this page free. It links to your VidhiSangh profile, colleagues can find and connect with you, '
            f'and you can tell us if anything here is not yours.</p>'
            f'<p class="actions"><a class="primary" href="{register}" rel="nofollow">Claim this page</a>'
            f'<a class="ghost" href="{login}" rel="nofollow">Already a member? Sign in</a></p></section>')


def _remove_block(page: CounselPage) -> str:
    return f"""<details class="remove"><summary>Remove this page</summary>
<form method="post" action="/api/v1/counsel/pages/{page.id}/remove">
  <p>If this page is about you and you would rather it did not exist, tell us where we can reach you and it comes down at once.</p>
  <label>Your email address or mobile number<input name="contact" required minlength="5" maxlength="320" autocomplete="off" /></label>
  <label>Reason (optional)<textarea name="note" rows="2" maxlength="500"></textarea></label>
  <input class="hp" type="text" name="website" tabindex="-1" autocomplete="off" aria-hidden="true" />
  <button type="submit">Remove the page</button>
</form></details>"""


def _letters_nav(court_slug: str, present: set[str], current: str | None = None) -> str:
    items = []
    for letter in LETTERS:
        if letter == current:
            items.append(f"<span><b>{letter.upper()}</b></span>")
        elif letter in present:
            items.append(f'<a href="/advocates/{court_slug}/index/{letter}/">{letter.upper()}</a>')
        else:
            items.append(f"<span>{letter.upper()}</span>")
    return f'<nav class="letters" aria-label="By initial">{"".join(items)}</nav>'


def _name_item(p: CounselPage) -> str:
    return f'<li><a href="{p.path}">{escape(p.name)}</a> <small>({_n(p.appearances)})</small></li>'


# ── Routes ───────────────────────────────────────────────────────────
@router.get("/advocates", include_in_schema=False)
async def advocates_redirect() -> RedirectResponse:
    return RedirectResponse("/advocates/", status_code=301)


@router.get("/advocates/", response_class=HTMLResponse)
async def advocates_index(session: AsyncSession = Depends(get_auth_session)) -> Response:
    svc = CounselService(session)
    courts = await svc.court_counts()
    items = "".join(
        f'<li><a href="/advocates/{escape(slug)}/">{escape(court_short(court))}</a>'
        f'<p>{_n(pages)} advocates named in {_n(apps)} published orders and judgments</p></li>'
        for court, slug, pages, apps in courts)
    total_pages = sum(p for _, _, p, _ in courts)
    body = f"""<p class="eyebrow">Court record</p>
<h1>Advocates, as the courts record them</h1>
<p class="lede">Every published order and judgment names the counsel who appeared. VidhiSangh has gathered those names
from {_n(sum(a for *_, a in courts))} orders and judgments into {_n(total_pages)} pages, one per advocate per court: how
often the name appears, since when, and the latest matters. Find your own page, claim it free, and it links to your profile.</p>
<form class="search" action="/advocates/search/" method="get" role="search">
  <input type="search" name="q" placeholder="Advocate's name as the court spells it" aria-label="Advocate's name" required minlength="3" maxlength="80" />
  <select name="court" aria-label="Court"><option value="">Any court</option>{''.join(f'<option value="{escape(s)}">{escape(court_short(c))}</option>' for c, s, _, _ in courts)}</select>
  <button type="submit">Search</button>
</form>
<h2>By court</h2>
<ul class="list">{items}</ul>
{_cta()}
<p class="note">Names are as the court registry recorded them, so one spelling may cover more than one advocate and one advocate may
appear under several spellings. Nothing here is a rating or a recommendation; VidhiSangh does not solicit work for advocates.</p>"""
    json_ld = {"@context": "https://schema.org", "@type": "CollectionPage", "name": "Advocates by court", "url": f"{SITE}/advocates/"}
    return _shell(title="Advocates by court, from the courts' published orders | VidhiSangh",
                  description=f"{_n(total_pages)} advocates named as counsel in the published orders and judgments of India's courts: "
                              "how often, since when, and the latest matters. Claim your page free on VidhiSangh.",
                  path="/advocates/", body=body, json_ld=json_ld)


@router.get("/advocates/search/", response_class=HTMLResponse)
async def advocates_search(q: str = Query("", max_length=80), court: str = Query("", max_length=60),
                           session: AsyncSession = Depends(get_auth_session)) -> Response:
    svc = CounselService(session)
    results = await svc.search(q, court or None, limit=50) if len(q.strip()) >= 3 else []
    items = "".join(f'<li><a href="{p.path}">{escape(p.name)}</a><p>{escape(court_short(p.court))} · {_n(p.appearances)} '
                    f'appearances{f", latest {_day(p.last_date)}" if p.last_date else ""}</p></li>' for p in results)
    body = f"""<nav class="crumbs" aria-label="Breadcrumb"><a href="/advocates/">Advocates</a> › <span>Search</span></nav>
<h1>Advocates named “{escape(q.strip())}”</h1>
<form class="search" action="/advocates/search/" method="get" role="search">
  <input type="search" name="q" value="{escape(q)}" aria-label="Advocate's name" required minlength="3" maxlength="80" />
  <input type="hidden" name="court" value="{escape(court)}" />
  <button type="submit">Search</button>
</form>
{f'<ul class="list">{items}</ul>' if items else '<p class="lede">No page matches. Try the surname alone, or the initials as the court writes them (“K.S. Awasthi”).</p>'}
{_cta()}"""
    return _shell(title=f"Advocates named {q.strip()} | VidhiSangh", description="Search the court record for an advocate's name.",
                  path="/advocates/search/", body=body, json_ld={"@context": "https://schema.org", "@type": "SearchResultsPage"},
                  index=False, cache="no-store")


@router.get("/advocates/removed/", response_class=HTMLResponse)
async def advocates_removed() -> Response:
    body = """<p class="eyebrow">Done</p>
<h1>The page has been removed</h1>
<p class="lede">It is no longer shown and will not be listed again. Search engines drop their copy within a few days. If you
asked by mistake, write to <a href="mailto:grievance@vidhisangh.com">grievance@vidhisangh.com</a>.</p>
<p class="actions"><a class="primary" href="/advocates/">Advocates by court</a><a class="ghost" href="/">VidhiSangh home</a></p>"""
    return _shell(title="Page removed | VidhiSangh", description="The page has been removed.", path="/advocates/removed/",
                  body=body, json_ld={"@context": "https://schema.org", "@type": "WebPage", "name": "Page removed"},
                  index=False, cache="no-store")


async def _present_letters(session: AsyncSession, court_slug: str) -> set[str]:
    rows = await session.execute(
        select(func.substr(CounselPage.slug, 1, 1)).where(
            CounselPage.court_slug == court_slug, CounselPage.status == PageStatus.LISTED, CounselPage.appearances > 0,
            CounselPage.deleted_at.is_(None)).distinct())
    return {r[0] for r in rows.all() if r[0]}


@router.get("/advocates/{court_slug}/", response_class=HTMLResponse)
async def court_page(court_slug: str, session: AsyncSession = Depends(get_auth_session)) -> Response:
    court = next((c for c, (s, _) in COURTS.items() if s == court_slug), None)
    listed = (CounselPage.court_slug == court_slug, CounselPage.status == PageStatus.LISTED, CounselPage.appearances > 0,
              CounselPage.deleted_at.is_(None))
    if court is None:
        court = await session.scalar(select(CounselPage.court).where(*listed).limit(1))
        if court is None:
            return not_found_page("court")
    pages, apps = (await session.execute(select(func.count(), func.sum(CounselPage.appearances)).where(*listed))).one()
    if not pages:
        return not_found_page("court")
    recent = (await session.scalars(select(CounselPage).where(*listed).order_by(CounselPage.last_date.desc().nulls_last(), CounselPage.name).limit(RECENT))).all()
    short = court_short(court)
    body = f"""<nav class="crumbs" aria-label="Breadcrumb"><a href="/advocates/">Advocates</a> › <span>{escape(short)}</span></nav>
<p class="eyebrow">Court record</p>
<h1>Advocates of the {escape(short)}</h1>
<p class="lede">{_n(pages)} advocates named as counsel in {_n(int(apps or 0))} published orders and judgments of the {escape(short)}.
Find your name, claim your page free, and it links to your VidhiSangh profile.</p>
<form class="search" action="/advocates/search/" method="get" role="search">
  <input type="search" name="q" placeholder="Name as the court spells it" aria-label="Advocate's name" required minlength="3" maxlength="80" />
  <input type="hidden" name="court" value="{escape(court_slug)}" />
  <button type="submit">Search</button>
</form>
<h2>By initial</h2>
{_letters_nav(court_slug, await _present_letters(session, court_slug))}
<h2>Recently recorded</h2>
<p class="small">Advocates whose latest recorded appearance is the most recent.</p>
<ul class="names">{''.join(_name_item(p) for p in recent)}</ul>
{_cta()}"""
    json_ld = {"@context": "https://schema.org", "@type": "CollectionPage", "name": f"Advocates of the {short}", "url": f"{SITE}/advocates/{court_slug}/"}
    return _shell(title=f"Advocates of the {short}, from its published orders | VidhiSangh",
                  description=f"{_n(pages)} advocates named as counsel in {_n(int(apps or 0))} published orders and judgments of the {short}. "
                              "Find your page and claim it free on VidhiSangh.",
                  path=f"/advocates/{court_slug}/", body=body, json_ld=json_ld)


@router.get("/advocates/{court_slug}/index/{letter}/", response_class=HTMLResponse)
async def letter_page(court_slug: str, letter: str, page: int = Query(1, ge=1, le=500),
                      session: AsyncSession = Depends(get_auth_session)) -> Response:
    letter = letter.lower()
    if letter not in LETTERS:
        return not_found_page()
    listed = (CounselPage.court_slug == court_slug, CounselPage.status == PageStatus.LISTED, CounselPage.appearances > 0,
              CounselPage.deleted_at.is_(None), CounselPage.slug.like(f"{letter}%"))
    total = int(await session.scalar(select(func.count()).where(*listed)) or 0)
    if not total:
        return not_found_page()
    rows = (await session.scalars(select(CounselPage).where(*listed).order_by(CounselPage.slug)
                                  .offset((page - 1) * LETTER_PAGE).limit(LETTER_PAGE))).all()
    if not rows:
        return not_found_page()
    court = rows[0].court
    short = court_short(court)
    last = (total + LETTER_PAGE - 1) // LETTER_PAGE
    base = f"/advocates/{court_slug}/index/{letter}/"
    pager = ""
    if last > 1:
        prev_ = f'<a href="{base}{f"?page={page - 1}" if page > 2 else ""}">‹ Previous</a>' if page > 1 else ""
        next_ = f'<a href="{base}?page={page + 1}">Next ›</a>' if page < last else ""
        pager = f'<nav class="pager" aria-label="Pages">{prev_}<span>Page {page} of {last}</span>{next_}</nav>'
    body = f"""<nav class="crumbs" aria-label="Breadcrumb"><a href="/advocates/">Advocates</a> › <a href="/advocates/{court_slug}/">{escape(short)}</a> › <span>{letter.upper()}</span></nav>
<p class="eyebrow">{escape(short)}</p>
<h1>Advocates beginning with {letter.upper()}</h1>
<p class="lede">{_n(total)} names, in the court's spelling, with the number of published orders and judgments naming each.</p>
{_letters_nav(court_slug, await _present_letters(session, court_slug), letter)}
<ul class="names">{''.join(_name_item(p) for p in rows)}</ul>
{pager}
{_cta()}"""
    path = base + (f"?page={page}" if page > 1 else "")
    json_ld = {"@context": "https://schema.org", "@type": "CollectionPage", "name": f"Advocates of the {short}: {letter.upper()}", "url": SITE + path}
    return _shell(title=f"Advocates of the {short} beginning with {letter.upper()}{f', page {page}' if page > 1 else ''} | VidhiSangh",
                  description=f"{_n(total)} advocates of the {short} whose recorded name begins with {letter.upper()}.",
                  path=path, body=body, json_ld=json_ld)


@router.get("/advocates/{court_slug}/{slug}/", response_class=HTMLResponse)
async def counsel_page(court_slug: str, slug: str, invite: str | None = Query(None, max_length=64),
                       session: AsyncSession = Depends(get_auth_session)) -> Response:
    svc = CounselService(session)
    page = await svc.page_by_path(court_slug, slug)
    if page is None or (page.appearances <= 0 and page.status != PageStatus.HIDDEN):
        return not_found_page("page")
    if page.status == PageStatus.HIDDEN:
        body = """<p class="eyebrow">Removed</p>
<h1>This page was removed at the advocate's request</h1>
<p class="lede">VidhiSangh takes a page down as soon as the person it names asks. The court's orders themselves remain public on the court's website.</p>
<p class="actions"><a class="primary" href="/advocates/">Advocates by court</a><a class="ghost" href="/">VidhiSangh home</a></p>"""
        return _shell(title="Page removed | VidhiSangh", description="This page was removed at the advocate's request.",
                      path=page.path, body=body, json_ld={"@context": "https://schema.org", "@type": "WebPage", "name": "Page removed"},
                      status=410, index=False, cache="no-store")

    matters = await svc.matters(page)
    claimant = await _claimant(session, page)
    short = court_short(page.court)
    spellings = set(page.spellings or [])
    others = [s for s in (page.spellings or []) if s != page.name and s != page.spellings[0]]
    first_year = page.first_date.year if page.first_date else None
    span = (f" from {first_year} to {_day(page.last_date)}" if first_year and page.last_date and page.last_date.year != first_year
            else (f" in {first_year}" if first_year else ""))
    sides = []
    if page.petitioner_appearances:
        sides.append(f"{_n(page.petitioner_appearances)} for the petitioner or appellant")
    if page.respondent_appearances:
        sides.append(f"{_n(page.respondent_appearances)} for the respondent")
    shown = len(matters)
    more = page.appearances - shown
    see_all = (f'<p class="small">Showing the latest {shown}. <a href="/app/research?advocate={quote(page.name)}" rel="nofollow">'
               f'See all {_n(page.appearances)} in the app</a> (free account).</p>') if more > 0 else ""
    recorded_as = f'<p class="small">Also recorded as: {escape(", ".join(others[:6]))}.</p>' if others else ""
    share = escape(f"https://wa.me/?text={quote(f'{page.name}: {page.appearances} {short} orders on VidhiSangh {SITE}{page.path}', safe='')}")
    body = f"""<nav class="crumbs" aria-label="Breadcrumb"><a href="/advocates/">Advocates</a> › <a href="/advocates/{court_slug}/">{escape(short)}</a> › <span>{escape(page.name)}</span></nav>
<p class="eyebrow">{escape(short)} · court record</p>
<h1>{escape(page.name)}</h1>
<p class="lede">Named as counsel in {_n(page.appearances)} published orders and judgments of the {escape(short)}{escape(span)}.</p>
<div class="counts">
  <div><b>{_n(page.appearances)}</b><span>orders and judgments</span></div>
  {f'<div><b>{_n(page.recent_appearances)}</b><span>since January 2022</span></div>' if page.recent_appearances else ''}
  {f'<div><b>{_day(page.last_date)}</b><span>latest recorded</span></div>' if page.last_date else ''}
</div>
{f'<p class="small">{escape("; ".join(sides))}.</p>' if sides else ''}
{recorded_as}
{_claim_block(page, claimant, invite)}
<h2>Latest matters on the record</h2>
<ul class="matters">{''.join(_matter_item(j, spellings) for j in matters) or '<li>The orders are being indexed; check back tomorrow.</li>'}</ul>
{see_all}
<p class="actions"><a class="wa" href="{share}" rel="noopener" target="_blank">Share on WhatsApp</a></p>
{_cta()}
<p class="note">This page is compiled from the {escape(short)}'s published orders and judgments. The name is as the court recorded it,
so it may belong to more than one advocate, and the same advocate may appear under other spellings. It is not a rating, a ranking
or a recommendation, and VidhiSangh does not solicit work for anyone (Bar Council of India Rules, Part VI, Chapter II, Section IV, Rule 36).</p>
{_remove_block(page)}"""
    description = (f"{page.name} is named as counsel in {_n(page.appearances)} published orders and judgments of the {short}"
                   f"{span}. Court record on VidhiSangh; claim the page free.")
    json_ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "ProfilePage", "url": f"{SITE}{page.path}", "dateModified": page.updated_at.date().isoformat() if page.updated_at else None,
         "mainEntity": {"@type": "Person", "name": page.name, "jobTitle": "Advocate", "description": description}},
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Advocates", "item": f"{SITE}/advocates/"},
            {"@type": "ListItem", "position": 2, "name": short, "item": f"{SITE}/advocates/{court_slug}/"},
            {"@type": "ListItem", "position": 3, "name": page.name, "item": f"{SITE}{page.path}"}]},
    ]}
    return _shell(title=f"{page.name}, Advocate, {short}: {_n(page.appearances)} orders on record | VidhiSangh",
                  description=description, path=page.path, body=body, json_ld=json_ld,
                  index=page.appearances >= SITEMAP_MIN, cache="public, max-age=3600" if not invite else "no-store")


# ── Sitemaps: an index, then one file per court and 20,000 names ─────
def _sitemap_where(court_slug: str | None = None):  # noqa: ANN202
    conds = [CounselPage.status == PageStatus.LISTED, CounselPage.appearances >= SITEMAP_MIN, CounselPage.deleted_at.is_(None)]
    if court_slug:
        conds.append(CounselPage.court_slug == court_slug)
    return conds


@router.get("/sitemap-advocates.xml")
async def advocates_sitemap_index(session: AsyncSession = Depends(get_auth_session)) -> Response:
    rows = (await session.execute(
        select(CounselPage.court_slug, func.count(), func.max(CounselPage.updated_at)).where(*_sitemap_where())
        .group_by(CounselPage.court_slug).order_by(CounselPage.court_slug))).all()
    maps = []
    for slug, n, updated in rows:
        for chunk in range(1, (int(n) + SITEMAP_CHUNK - 1) // SITEMAP_CHUNK + 1):
            lastmod = f"<lastmod>{updated.date().isoformat()}</lastmod>" if updated else ""
            maps.append(f"<sitemap><loc>{SITE}/sitemap-advocates-{slug}-{chunk}.xml</loc>{lastmod}</sitemap>")
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
           + "\n".join(maps) + "\n</sitemapindex>\n")
    return Response(xml, media_type="application/xml", headers={"Cache-Control": "public, max-age=3600"})


@router.get("/sitemap-advocates-{court_slug}-{chunk}.xml")
async def advocates_sitemap(court_slug: str, chunk: int, session: AsyncSession = Depends(get_auth_session)) -> Response:
    if chunk < 1 or chunk > 500:
        return Response(status_code=404)
    rows = (await session.execute(
        select(CounselPage.slug, CounselPage.updated_at).where(*_sitemap_where(court_slug)).order_by(CounselPage.slug)
        .offset((chunk - 1) * SITEMAP_CHUNK).limit(SITEMAP_CHUNK))).all()
    if not rows:
        return Response(status_code=404)
    urls = [f"<url><loc>{SITE}/advocates/{court_slug}/</loc><changefreq>daily</changefreq></url>"] if chunk == 1 else []
    for slug, updated in rows:
        lastmod = f"<lastmod>{updated.date().isoformat()}</lastmod>" if updated else ""
        urls.append(f"<url><loc>{SITE}/advocates/{court_slug}/{slug}/</loc>{lastmod}</url>")
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
           + "\n".join(urls) + "\n</urlset>\n")
    return Response(xml, media_type="application/xml", headers={"Cache-Control": "public, max-age=3600"})


def page_id_or_none(value: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(value)
    except ValueError:
        return None
