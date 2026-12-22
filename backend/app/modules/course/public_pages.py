"""The public page of a course certificate, ``/certificates/<code>/`` (nginx proxies it here).

Anyone with the link can check a certificate is genuine: the name it was issued to, the date, the score
and what the course covers. Not indexed by search engines (a member's achievement, not site content).
The link preview uses the certificate's share card.
"""

from __future__ import annotations

from html import escape

from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_auth_session
from app.modules.course import service
from app.modules.research.public_pages import SITE, _page, not_found_page, whatsapp_url

router = APIRouter(tags=["Public certificates"], include_in_schema=False)

JOIN = "/auth/register?utm_source=certificate"
FOOTER = ("Certificates are issued by VidhiSangh to members who finish all 30 lessons of the course and answer at "
          "least 60 per cent of its questions right. The course is a study aid, not legal advice.")


def certificate_text(name: str, issued: str, pct: int) -> str:
    return f"{name} completed {service.TITLE} on VidhiSangh on {issued} with {pct}% of the answers right."


@router.get("/certificates/{code}/", response_class=HTMLResponse)
async def certificate_page(code: str, session: AsyncSession = Depends(get_auth_session)) -> HTMLResponse:
    e = await service.certificate_by_code(session, code)
    if e is None or not e.certificate_name or e.certificate_issued_at is None:
        return not_found_page("certificate")
    from app.modules.brief.service import IST

    issued = e.certificate_issued_at.astimezone(IST).strftime("%d/%m/%Y")
    pct = service.percent(e.score)
    path = f"/certificates/{e.certificate_code}/"
    acts = sorted({(l["act"], l["section"]) for l in service.lessons()}, key=lambda x: ("bns", "bnss", "bsa").index(x[0]))
    covered = {a: [s for act, s in acts if act == a] for a in ("bns", "bnss", "bsa")}
    names = {"bns": "Bharatiya Nyaya Sanhita", "bnss": "Bharatiya Nagarik Suraksha Sanhita", "bsa": "Bharatiya Sakshya Adhiniyam"}
    lines = "".join(f"<li><strong>{names[a]}, 2023:</strong> sections {escape(', '.join(s))}</li>" for a, s in covered.items() if s)
    share = f"{e.certificate_name}: {service.TITLE}, VidhiSangh certificate"
    body = f"""<p class="eyebrow">VidhiSangh certificate</p>
<h1>{escape(e.certificate_name)}</h1>
<p class="lede">completed <strong>{escape(service.TITLE)}</strong> on VidhiSangh on {escape(issued)},
answering {pct}% of the course's {service.total_questions()} questions right.</p>
<p class="facts">Certificate number <strong>{escape(e.certificate_code)}</strong>. This page is the record: if it opens at
vidhisangh.com, the certificate is genuine.</p>
<section class="hn"><h2>What the course covers</h2>
<p>One section a day for 30 days, from the three laws that replaced the IPC, the CrPC and the Evidence Act on
1 July 2024: what each section says, what changed from the old law, the Supreme Court judgments on it, and three
questions a day.</p>
<ul>{lines}</ul></section>
<p class="actions"><a class="primary" href="{JOIN}" rel="nofollow">Take the course free</a>
<a class="ghost" href="{whatsapp_url(share, path)}" rel="nofollow">Share on WhatsApp</a></p>
"""
    response = _page(
        title=f"{e.certificate_name} — {service.TITLE} | VidhiSangh certificate",
        description=certificate_text(e.certificate_name, issued, pct),
        path=path, body=body, image=f"{SITE}/api/v1/share-cards/certificates/{e.certificate_code}.jpg",
        json_ld={"@context": "https://schema.org", "@type": "EducationalOccupationalCredential",
                 "name": service.TITLE, "credentialCategory": "certificate",
                 "recognizedBy": {"@type": "Organization", "name": "VidhiSangh", "url": SITE},
                 "url": f"{SITE}{path}"},
        noindex=True, footer=FOOTER,
    )
    response.headers["X-Robots-Tag"] = "noindex"
    return response
