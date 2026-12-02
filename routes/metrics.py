import re
from collections import Counter
from datetime import timedelta

from fastapi import APIRouter, Depends, Query

import data
from errors import doc_errors
from models.metrics import BuildStats, ContentStats, DayViews, MetricsOut, PostCounts, TopPost, ViewStats
from models.user import UserInternal
from security import require_admin
from utils import now

router = APIRouter(prefix="/metrics", tags=["Métricas"])

BLOCK_ORDER = ["heading", "paragraph", "image", "quote", "list", "code", "divider"]


def count_words(block) -> int:
    """Palabras de un bloque (texto, pie de foto, elementos de lista y código)."""
    parts = [getattr(block, name, None) for name in ("text", "caption", "code", "author")]
    parts += list(getattr(block, "items", []) or [])
    return sum(len(re.findall(r"\w+", p)) for p in parts if p)


@router.get("", response_model=MetricsOut, summary="Métricas del CMS y del blog (solo admin)",
            responses=doc_errors(400, 401, 403))
def get_metrics(
    days: int = Query(14, ge=7, le=90, description="Días que cubre la gráfica de visitas"),
    tz_offset: int = Query(0, alias="tzOffset", ge=-720, le=840,
                           description="Minutos de diferencia con UTC, para agrupar por día local (Guatemala: -360)"),
    admin: UserInternal = Depends(require_admin),
) -> MetricsOut:
    current = now()
    local_day = lambda dt: (dt + timedelta(minutes=tz_offset)).date()  # día en la zona horaria del usuario
    today = local_day(current)

    # ---------- Posts ----------
    posts = data.list_posts()
    all_views = data.list_views()
    site = data.get_site()
    published = sum(1 for p in posts if p.status == "published")

    # ---------- Visitas ----------
    first_day = today - timedelta(days=days - 1)
    prev_first = first_day - timedelta(days=days)
    per_day = Counter(local_day(v["at"]) for v in all_views)
    by_day = [DayViews(date=first_day + timedelta(days=i), views=per_day.get(first_day + timedelta(days=i), 0))
              for i in range(days)]
    period = sum(d.views for d in by_day)
    previous = sum(n for day, n in per_day.items() if prev_first <= day < first_day)

    # ---------- Más vistos ----------
    by_slug = Counter(v["slug"] for v in all_views)
    cms_by_slug = {p.slug: p for p in posts}
    deleted = data.deleted_titles()  # los posts eliminados siguen contando sus visitas
    top = []
    for slug, views in by_slug.most_common(5):
        post = cms_by_slug.get(slug) or site.get(slug)
        title = post.title if post else deleted.get(slug, slug)
        top.append(TopPost(slug=slug, title=title, views=views,
                           post_id=cms_by_slug[slug].id if slug in cms_by_slug else None))

    # ---------- Contenido ----------
    blocks = [b for p in posts for b in p.blocks]
    types = Counter(b.type for b in blocks)

    # ---------- Generaciones ----------
    builds = data.list_builds(site_id=1)  # las métricas cuentan las generaciones del blog
    ready = [b for b in builds if b["status"] == "ready"]

    return MetricsOut(
        generated_at=current,
        posts=PostCounts(total=len(posts), published=published, drafts=len(posts) - published),
        views=ViewStats(total=len(all_views), period_days=days, period=period, previous_period=previous, by_day=by_day),
        top_posts=top,
        content=ContentStats(
            blocks=len(blocks),
            words=sum(count_words(b) for b in blocks),
            avg_blocks_per_post=round(len(blocks) / len(posts), 1) if posts else 0,
            by_type={t: types.get(t, 0) for t in BLOCK_ORDER},
        ),
        builds=BuildStats(
            total=len(builds),
            ready=len(ready),
            failed=sum(1 for b in builds if b["status"] == "failed"),
            last_ready_at=max((b["finished_at"] for b in ready), default=None),
        ),
    )
