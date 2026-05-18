# SQLAlchemy table model for storing every LLM request + its cost.
# Each row = one API call. We use this to power the /admin/dashboard.

from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Integer, String

from app.core.db import Base


class Request(Base):
    """One row per LLM call — who made it, what model, how many tokens, what it cost."""
    __tablename__ = "requests"

    # Primary key — auto-incremented by SQLite
    id = Column(Integer, primary_key=True, autoincrement=True)

    # The user's UUID from JWT (indexed so we can GROUP BY tenant quickly)
    tenant_id = Column(String, nullable=False, index=True)

    # A unique ID we generate per HTTP request (for tracing / deduplication)
    request_id = Column(String, nullable=False)

    # When the call happened (indexed so we can filter by today efficiently)
    timestamp = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        index=True,
        nullable=False,
    )

    # Which model was called, e.g. "gpt-4o-mini" or "claude-haiku-4-5-20251001"
    model = Column(String, nullable=False)

    # Token counts from the provider's usage object
    input_tokens = Column(Integer, nullable=False)
    output_tokens = Column(Integer, nullable=False)
    cached_tokens = Column(Integer, default=0, nullable=False)

    # Cost in micro-USD (1 USD = 1,000,000 micro-USD).
    # Storing as int avoids floating-point rounding when summing millions of rows.
    cost_micro_usd = Column(Integer, nullable=False)

    # How long the LLM call took (wall-clock time, not queue time)
    latency_ms = Column(Integer, nullable=False)

    # "success" or "error"
    status = Column(String, nullable=False)
