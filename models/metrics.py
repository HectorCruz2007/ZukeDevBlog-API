from datetime import date, datetime
from typing import Dict, List, Optional

from models.base import CamelModel


class PostCounts(CamelModel):
    total: int
    published: int
    drafts: int


class DayViews(CamelModel):
    date: date
    views: int


class ViewStats(CamelModel):
    total: int  # desde siempre
    period_days: int  # días que cubre by_day
    period: int  # visitas en los últimos period_days
    previous_period: int  # visitas en los period_days anteriores (para comparar)
    by_day: List[DayViews]


class TopPost(CamelModel):
    slug: str
    title: str
    views: int
    post_id: Optional[int] = None  # None si el post ya se eliminó del CMS


class ContentStats(CamelModel):
    blocks: int
    words: int
    avg_blocks_per_post: float
    by_type: Dict[str, int]


class BuildStats(CamelModel):
    total: int
    ready: int
    failed: int
    last_ready_at: Optional[datetime] = None


class MetricsOut(CamelModel):
    """Respuesta de GET /metrics."""

    generated_at: datetime
    posts: PostCounts
    views: ViewStats
    top_posts: List[TopPost]
    content: ContentStats
    builds: BuildStats
