import logging
import time
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException

from app.core.dependencies import get_anthropic_provider, get_current_user, get_openai_provider
from app.core.pricing import calculate_cost_micro_usd
from app.models.schemas import CachedChatRequest, CachedChatResponse
from app.providers.anthropic_provider import AnthropicProvider
from app.providers.openai_provider import OpenAIProvider
from app.services.prompts import get_system_prompt
from app.services.user_service import User

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/v1", tags=["cached-chat"])


async def _save_request(
    tenant_id: str,
    request_id: str,
    model: str,
    input_tokens: int,
    output_tokens: int,
    cached_tokens: int,
    cost_micro_usd: int,
    latency_ms: int,
    status: str,
) -> None:
    """
    Background task: write one row to the requests table.

    We create a fresh DB session here instead of receiving one from Depends()
    because Depends() sessions are closed before background tasks run.
    """
    from app.core.db import AsyncSessionLocal
    from app.models.db_models import Request

    async with AsyncSessionLocal() as session:
        row = Request(
            tenant_id=tenant_id,
            request_id=request_id,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cached_tokens=cached_tokens,
            cost_micro_usd=cost_micro_usd,
            latency_ms=latency_ms,
            status=status,
        )
        session.add(row)
        await session.commit()

    logger.info("request_saved", extra={
        "event": "request_saved",
        "tenant_id": tenant_id,
        "model": model,
        "cost_micro_usd": cost_micro_usd,
        "latency_ms": latency_ms,
    })


@router.post("/chat-cached", response_model=CachedChatResponse)
async def chat_cached(
    body: CachedChatRequest,
    background_tasks: BackgroundTasks,
    # current_user gives us the tenant_id for cost attribution
    current_user: User = Depends(get_current_user),
    anthropic_provider: AnthropicProvider = Depends(get_anthropic_provider),
    openai_provider: OpenAIProvider = Depends(get_openai_provider),
) -> CachedChatResponse:
    try:
        system_prompt = get_system_prompt(body.prompt_name)
    except KeyError as e:
        raise HTTPException(status_code=422, detail=str(e))

    provider_name = body.provider.lower()
    # Unique ID for this request — stored in DB so we can trace individual calls
    request_id = str(uuid.uuid4())
    status = "success"

    # --- start the clock before calling the LLM ---
    start_time = time.perf_counter()

    try:
        if provider_name == "anthropic":
            reply, input_tokens, output_tokens, cached_tokens = anthropic_provider.generate(
                system_prompt=system_prompt,
                user_message=body.user_message,
            )
            model = anthropic_provider._model
        elif provider_name == "openai":
            reply, input_tokens, output_tokens, cached_tokens = openai_provider.generate(
                system_prompt=system_prompt,
                user_message=body.user_message,
            )
            model = openai_provider._model
        else:
            raise HTTPException(
                status_code=422,
                detail=f"Unknown provider '{body.provider}'. Use 'anthropic' or 'openai'.",
            )
    except HTTPException:
        raise
    except Exception as e:
        status = "error"
        logger.error("llm_all_retries_failed", extra={
            "event": "llm_all_retries_failed",
            "provider": provider_name,
            "error": str(e),
        })
        raise HTTPException(status_code=502, detail=f"LLM error after all retries: {e}")
    finally:
        # Always record latency, even on error paths
        latency_ms = round((time.perf_counter() - start_time) * 1000)

    # --- calculate cost ---
    cost_micro_usd = calculate_cost_micro_usd(
        model=model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cached_tokens=cached_tokens,
    )

    # --- fire-and-forget: save to DB after the response is sent ---
    # BackgroundTasks runs after the HTTP response is returned to the client,
    # so this DB write never adds latency that the user feels.
    background_tasks.add_task(
        _save_request,
        tenant_id=current_user.id,
        request_id=request_id,
        model=model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cached_tokens=cached_tokens,
        cost_micro_usd=cost_micro_usd,
        latency_ms=latency_ms,
        status=status,
    )

    total_tokens = input_tokens + output_tokens
    cache_hit_rate = round(cached_tokens / total_tokens, 4) if total_tokens > 0 else 0.0

    logger.info("cached_chat_done", extra={
        "event": "cached_chat_done",
        "provider": provider_name,
        "model": model,
        "tenant_id": current_user.id,
        "cached_tokens": cached_tokens,
        "total_tokens": total_tokens,
        "cache_hit_rate": cache_hit_rate,
        "cost_micro_usd": cost_micro_usd,
        "latency_ms": latency_ms,
    })

    return CachedChatResponse(
        reply=reply,
        cached_tokens=cached_tokens,
        total_tokens=total_tokens,
        cache_hit_rate=cache_hit_rate,
    )
