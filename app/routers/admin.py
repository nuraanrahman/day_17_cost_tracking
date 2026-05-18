"""
GET /admin/dashboard — cost & usage summary for today.

Protected by X-Admin-Token header (set ADMIN_TOKEN in .env).
This endpoint never goes through JWT auth — it's for internal ops tooling only.
"""

import logging
from datetime import date

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_db
from app.models.db_models import Request

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin", tags=["admin"])


def _check_admin_token(x_admin_token: str = Header(...)) -> None:
    """
    FastAPI dependency that reads X-Admin-Token from the request header
    and rejects the request if it doesn't match the value in .env.
    """
    settings = get_settings()
    if x_admin_token != settings.admin_token:
        raise HTTPException(status_code=403, detail="Invalid admin token.")


@router.get("/dashboard", dependencies=[Depends(_check_admin_token)])
async def dashboard(db: AsyncSession = Depends(get_db)) -> dict:
    """
    Returns today's usage summary:
      - total requests, total cost, unique tenants, cache hit rate
      - top 10 tenants by cost
      - top 10 models by cost
    """
    today = date.today().isoformat()  # e.g. "2025-05-18"

    # ── today's aggregate stats ───────────────────────────────────────────────
    # func.date() extracts just the date part from the timestamp column in SQLite
    agg_stmt = select(
        func.count(Request.id).label("total_requests"),
        func.coalesce(func.sum(Request.cost_micro_usd), 0).label("total_cost_micro"),
        func.count(func.distinct(Request.tenant_id)).label("unique_tenants"),
        func.coalesce(func.sum(Request.cached_tokens), 0).label("total_cached"),
        func.coalesce(func.sum(Request.input_tokens + Request.output_tokens), 0).label("total_tokens"),
    ).where(func.date(Request.timestamp) == today)

    agg_result = await db.execute(agg_stmt)
    agg = agg_result.one()

    total_requests = agg.total_requests
    total_cost_micro = agg.total_cost_micro
    unique_tenants = agg.unique_tenants
    total_cached = agg.total_cached
    total_tokens = agg.total_tokens

    # cache_hit_rate = what fraction of all tokens came from cache
    cache_hit_rate = round(total_cached / total_tokens, 4) if total_tokens > 0 else 0.0

    # ── top tenants by cost ───────────────────────────────────────────────────
    tenants_stmt = (
        select(
            Request.tenant_id,
            func.count(Request.id).label("requests"),
            func.coalesce(func.sum(Request.cost_micro_usd), 0).label("cost_micro"),
        )
        .where(func.date(Request.timestamp) == today)
        .group_by(Request.tenant_id)
        .order_by(func.sum(Request.cost_micro_usd).desc())
        .limit(10)
    )
    tenants_result = await db.execute(tenants_stmt)
    top_tenants = [
        {
            "tenant_id": row.tenant_id,
            "requests": row.requests,
            "cost_usd": round(row.cost_micro / 1_000_000, 6),
        }
        for row in tenants_result.all()
    ]

    # ── top models by cost ────────────────────────────────────────────────────
    models_stmt = (
        select(
            Request.model,
            func.coalesce(func.sum(Request.cost_micro_usd), 0).label("cost_micro"),
        )
        .where(func.date(Request.timestamp) == today)
        .group_by(Request.model)
        .order_by(func.sum(Request.cost_micro_usd).desc())
        .limit(10)
    )
    models_result = await db.execute(models_stmt)
    top_models = [
        {
            "model": row.model,
            "cost_usd": round(row.cost_micro / 1_000_000, 6),
        }
        for row in models_result.all()
    ]

    logger.info("dashboard_viewed", extra={"event": "dashboard_viewed", "date": today})

    return {
        "today": {
            "total_requests": total_requests,
            "total_cost_usd": round(total_cost_micro / 1_000_000, 6),
            "unique_tenants": unique_tenants,
            "cache_hit_rate": cache_hit_rate,
        },
        "top_tenants": top_tenants,
        "top_models": top_models,
    }
