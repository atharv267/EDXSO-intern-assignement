from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.db.base import get_db
from app.db.models import DemoCatalogItem
from app.security.rate_limit import get_client_ip, get_rate_limiter

router = APIRouter(prefix="/api/demo", tags=["demo"])


@router.get("/catalog")
async def list_demo_catalog(
    request: Request,
    limit: int = Query(default=12, ge=1, le=20),
    offset: int = Query(default=0, ge=0, le=100),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    limiter = get_rate_limiter(settings)
    limiter.check(
        scope="demo_catalog_ip",
        identifier=get_client_ip(request),
        limit=settings.rate_limit_demo_catalog_per_min_ip,
        window_seconds=60,
    )
    items = (
        (
            await db.execute(
                select(DemoCatalogItem)
                .where(DemoCatalogItem.is_fictional.is_(True))
                .order_by(DemoCatalogItem.slug.asc())
                .limit(limit)
                .offset(offset)
            )
        )
        .scalars()
        .all()
    )
    return {
        "fictional_notice": "All catalog entries are synthetic demo records.",
        "items": [
            {
                "slug": item.slug,
                "title": item.title,
                "category": item.category,
                "summary": item.summary,
            }
            for item in items
        ],
        "limit": limit,
        "offset": offset,
    }
