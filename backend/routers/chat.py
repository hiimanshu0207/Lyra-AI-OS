"""
Lyra AI OS — Chat Router
Handles conversation creation, message sending, streaming responses, and history.
"""
from __future__ import annotations

import json
import time
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from core.dependencies import PaginationParams, get_current_device_id
from core.events import (
    AIResponseStreamingEvent,
    ConversationCreatedEvent,
    MessageReceivedEvent,
    get_event_bus,
)
from core.exceptions import ConversationNotFoundError, NoAvailableProviderError
from core.logging import get_logger
from database import get_db
from models.conversation import Conversation
from models.message import Message
from repositories.conversation import ConversationRepository
from repositories.message import MessageRepository
from schemas.chat import (
    ChatMessageCreate,
    ChatResponse,
    ConversationCreate,
    ConversationDetailResponse,
    ConversationResponse,
    ConversationStreamRequest,
    ConversationUpdate,
    MessageResponse,
    StreamChunk,
)
from services.ai.base import AIMessage, MessageRole

logger = get_logger(__name__)
router = APIRouter(prefix="/api/chat", tags=["chat"])


def _build_message_response(msg: Message) -> MessageResponse:
    return MessageResponse(
        id=msg.id,
        conversation_id=msg.conversation_id,
        role=msg.role,
        content=msg.content,
        provider=msg.provider,
        model=msg.model,
        prompt_tokens=msg.prompt_tokens,
        completion_tokens=msg.completion_tokens,
        total_tokens=msg.total_tokens,
        latency_ms=msg.latency_ms,
        tool_calls=json.loads(msg.tool_calls or "[]"),
        tool_results=json.loads(msg.tool_results or "[]"),
        is_error=msg.is_error,
        error_message=msg.error_message,
        created_at=msg.created_at,
    )


def _build_conv_response(conv: Conversation) -> ConversationResponse:
    return ConversationResponse(
        id=conv.id,
        title=conv.title,
        summary=conv.summary,
        system_prompt=conv.system_prompt,
        provider=conv.provider,
        model=conv.model,
        message_count=conv.message_count,
        token_count=conv.token_count,
        is_pinned=conv.is_pinned,
        is_archived=conv.is_archived,
        tags=json.loads(conv.tags or "[]"),
        created_at=conv.created_at,
        updated_at=conv.updated_at,
    )


@router.post("/conversations", response_model=ConversationResponse, status_code=201)
async def create_conversation(
    body: ConversationCreate,
    db: AsyncSession = Depends(get_db),
    device_id: str = Depends(get_current_device_id),
):
    """Create a new conversation."""
    repo = ConversationRepository(db)
    conv = Conversation(
        title=body.title,
        system_prompt=body.system_prompt,
        provider=body.provider,
        model=body.model,
        tags=json.dumps(body.tags),
        device_id=device_id,
    )
    conv = await repo.create(conv)
    await get_event_bus().publish(ConversationCreatedEvent(
        conversation_id=conv.id, title=conv.title
    ))
    logger.info("conversation_created", id=conv.id, device=device_id)
    return _build_conv_response(conv)


@router.get("/conversations", response_model=list[ConversationResponse])
async def list_conversations(
    include_archived: bool = False,
    pagination: PaginationParams = Depends(),
    db: AsyncSession = Depends(get_db),
):
    repo = ConversationRepository(db)
    convs = await repo.list_active(
        skip=pagination.skip,
        limit=pagination.limit,
        include_archived=include_archived,
    )
    return [_build_conv_response(c) for c in convs]


@router.get("/conversations/{conversation_id}", response_model=ConversationDetailResponse)
async def get_conversation(
    conversation_id: str,
    db: AsyncSession = Depends(get_db),
):
    repo = ConversationRepository(db)
    conv = await repo.get_with_messages(conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail=f"Conversation {conversation_id} not found")

    response = _build_conv_response(conv)
    return ConversationDetailResponse(
        **response.model_dump(),
        messages=[_build_message_response(m) for m in conv.messages],
    )


@router.patch("/conversations/{conversation_id}", response_model=ConversationResponse)
async def update_conversation(
    conversation_id: str,
    body: ConversationUpdate,
    db: AsyncSession = Depends(get_db),
):
    repo = ConversationRepository(db)
    conv = await repo.get_by_id(conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")

    kwargs = body.model_dump(exclude_none=True)
    if "tags" in kwargs:
        kwargs["tags"] = json.dumps(kwargs["tags"])
    conv = await repo.update(conv, **kwargs)
    return _build_conv_response(conv)


@router.delete("/conversations/{conversation_id}", status_code=204)
async def delete_conversation(
    conversation_id: str,
    db: AsyncSession = Depends(get_db),
):
    repo = ConversationRepository(db)
    conv = await repo.get_by_id(conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    await repo.delete(conv)


@router.get("/conversations/{conversation_id}/messages", response_model=list[MessageResponse])
async def get_conversation_messages(
    conversation_id: str,
    db: AsyncSession = Depends(get_db),
    pagination: PaginationParams = Depends(),
):
    """List messages for a conversation (paginated)."""
    repo = MessageRepository(db)
    msgs = await repo.list_by_conversation(
        conversation_id,
        skip=pagination.skip,
        limit=pagination.limit,
    )
    return [_build_message_response(m) for m in msgs]


@router.post("/conversations/{conversation_id}/stream")
async def stream_conversation(
    conversation_id: str,
    body: ConversationStreamRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    device_id: str = Depends(get_current_device_id),
):
    """
    Stream an AI response for an existing conversation via SSE.
    Body: {content, provider?, model?, temperature?, max_tokens?, include_memory?}
    Returns: SSE stream of StreamChunk JSON objects.
    """
    provider_router  = request.app.state.provider_router
    memory_manager   = request.app.state.memory_manager
    audit_service    = request.app.state.audit_service
    plugin_loader    = request.app.state.plugin_loader

    conv_repo = ConversationRepository(db)
    msg_repo  = MessageRepository(db)

    conv = await conv_repo.get_with_messages(conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")

    # Build message history
    history = await msg_repo.get_recent_context(conv.id, limit=20)
    ai_messages: list[AIMessage] = []

    system_text = body.system_prompt or conv.system_prompt or ""
    if body.include_memory:
        mem_context = await memory_manager.get_context_for_prompt(db, body.content, conv.id)
        if mem_context:
            system_text = f"{system_text}\n\n{mem_context}".strip()

    for msg in history:
        role = MessageRole(msg.role) if msg.role in [r.value for r in MessageRole] else MessageRole.USER
        ai_messages.append(AIMessage(role=role, content=msg.content))

    ai_messages.append(AIMessage(role=MessageRole.USER, content=body.content))

    # Persist user message
    user_msg = Message(
        conversation_id=conv.id,
        role="user",
        content=body.content,
        device_id=device_id,
    )
    await msg_repo.create(user_msg)
    await get_event_bus().publish(MessageReceivedEvent(
        conversation_id=conv.id,
        message_id=user_msg.id,
        role="user",
        content=body.content,
    ))

    # Wrap for shared generator
    stream_body = ChatMessageCreate(
        content=body.content,
        conversation_id=conv.id,
        provider=body.provider,
        model=body.model,
        system_prompt=body.system_prompt,
        temperature=body.temperature,
        max_tokens=body.max_tokens,
        stream=True,
        include_memory=False,  # already resolved above
    )

    return StreamingResponse(
        _stream_response(
            provider_router, memory_manager, audit_service, plugin_loader,
            conv, user_msg, ai_messages, system_text, stream_body, db, device_id
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/send")
async def send_message(
    body: ChatMessageCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    device_id: str = Depends(get_current_device_id),
):
    """Send a message and receive an AI response. Supports streaming via SSE."""
    provider_router = request.app.state.provider_router
    memory_manager = request.app.state.memory_manager
    audit_service = request.app.state.audit_service
    plugin_loader = request.app.state.plugin_loader

    conv_repo = ConversationRepository(db)
    msg_repo = MessageRepository(db)

    # Get or create conversation
    if body.conversation_id:
        conv = await conv_repo.get_with_messages(body.conversation_id)
        if not conv:
            raise HTTPException(status_code=404, detail="Conversation not found")
    else:
        conv = Conversation(
            title=body.content[:60] + "..." if len(body.content) > 60 else body.content,
            provider=body.provider or provider_router.get_active_provider(),
            model=body.model,
            system_prompt=body.system_prompt,
            device_id=device_id,
        )
        conv = await conv_repo.create(conv)

    # Build context from existing messages
    history = await msg_repo.get_recent_context(conv.id, limit=20)
    ai_messages: list[AIMessage] = []

    # Inject system prompt
    system_text = body.system_prompt or conv.system_prompt or ""
    if body.include_memory:
        mem_context = await memory_manager.get_context_for_prompt(db, body.content, conv.id)
        if mem_context:
            system_text = f"{system_text}\n\n{mem_context}".strip()

    # Add conversation history
    for msg in history:
        role = MessageRole(msg.role) if msg.role in [r.value for r in MessageRole] else MessageRole.USER
        ai_messages.append(AIMessage(role=role, content=msg.content))

    # Add the new user message
    ai_messages.append(AIMessage(role=MessageRole.USER, content=body.content))

    # Persist user message
    user_msg = Message(
        conversation_id=conv.id,
        role="user",
        content=body.content,
        device_id=device_id,
    )
    user_msg = await msg_repo.create(user_msg)

    if body.stream:
        # Return SSE streaming response
        return StreamingResponse(
            _stream_response(
                provider_router, memory_manager, audit_service, plugin_loader,
                conv, user_msg, ai_messages, system_text, body, db, device_id
            ),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
            },
        )
    else:
        # Non-streaming
        start = time.perf_counter()
        try:
            ai_response = await provider_router.complete(
                messages=ai_messages,
                provider_override=body.provider,
                model=body.model,
                system_prompt=system_text or None,
                temperature=body.temperature,
                max_tokens=body.max_tokens,
                conversation_id=conv.id,
            )
            latency_ms = (time.perf_counter() - start) * 1000

            assistant_msg = Message(
                conversation_id=conv.id,
                role="assistant",
                content=ai_response.content,
                provider=ai_response.provider,
                model=ai_response.model,
                prompt_tokens=ai_response.prompt_tokens,
                completion_tokens=ai_response.completion_tokens,
                total_tokens=ai_response.total_tokens,
                latency_ms=latency_ms,
                device_id=device_id,
            )
            assistant_msg = await msg_repo.create(assistant_msg)
            await conv_repo.increment_message_count(conv.id, ai_response.total_tokens)

            await audit_service.log_ai_request(
                ai_response.provider, ai_response.model, conv.id,
                ai_response.total_tokens, device_id
            )
            return ChatResponse(
                message=_build_message_response(assistant_msg),
                conversation=_build_conv_response(conv),
            )
        except NoAvailableProviderError:
            raise HTTPException(
                status_code=503, detail="No AI providers available. Check your API keys."
            )


async def _stream_response(
    provider_router, memory_manager, audit_service, plugin_loader,
    conv, user_msg, ai_messages, system_text, body, db, device_id
):
    """Generator that yields SSE-formatted chunks."""
    import traceback
    from core.exceptions import NoAvailableProviderError
    from services.ai.tool_executor import (
        build_tool_schemas,
        execute_tool_calls,
        format_tool_results,
    )

    message_id = str(uuid4())
    content_buffer = []
    total_tokens = 0
    provider_used = ""
    model_used = ""
    final_tool_calls: list[dict] = []

    # Build Gemini function schemas from all loaded plugins
    try:
        tool_schemas = build_tool_schemas(plugin_loader)
    except Exception:
        tool_schemas = []

    try:
        async for chunk in provider_router.stream_chat(
            messages=ai_messages,
            provider_override=body.provider,
            model=body.model,
            system_prompt=system_text or None,
            temperature=body.temperature,
            max_tokens=body.max_tokens,
            conversation_id=conv.id,
            tools=tool_schemas or None,
        ):
            if chunk.is_final:
                if chunk.usage:
                    total_tokens = chunk.usage.get("total_tokens", 0)
                # Capture tool calls from the final chunk
                if chunk.tool_calls:
                    final_tool_calls = chunk.tool_calls
                # Don't yield 'done' yet if we have tool calls to execute
                if not final_tool_calls:
                    stream_chunk = StreamChunk(
                        type="done",
                        message_id=message_id,
                        conversation_id=conv.id,
                        provider=provider_used,
                        model=model_used,
                        metadata=chunk.usage or {},
                    )
                    yield f"data: {stream_chunk.model_dump_json()}\n\n"
            else:
                if chunk.content:
                    if not provider_used and hasattr(chunk, "provider"):
                        provider_used = chunk.provider or ""
                    if not model_used and hasattr(chunk, "model"):
                        model_used = chunk.model or ""
                content_buffer.append(chunk.content)
                stream_chunk = StreamChunk(
                    type="token",
                    content=chunk.content,
                    message_id=message_id,
                    conversation_id=conv.id,
                )
                yield f"data: {stream_chunk.model_dump_json()}\n\n"

        # ── Tool execution ────────────────────────────────────────────────────
        if final_tool_calls:
            logger.info(
                "executing_tool_calls",
                count=len(final_tool_calls),
                conversation_id=conv.id,
            )
            try:
                tool_results = await execute_tool_calls(final_tool_calls, plugin_loader)
                result_text = format_tool_results(tool_results)
            except Exception as exc:
                result_text = f"⚠️ Tool execution error: {exc}"
                logger.error("tool_execution_error", error=str(exc))

            # Stream the tool result as a visible message
            result_chunk = StreamChunk(
                type="token",
                content=result_text,
                message_id=message_id,
                conversation_id=conv.id,
            )
            yield f"data: {result_chunk.model_dump_json()}\n\n"
            content_buffer.append(result_text)

            # Now yield done
            done_chunk = StreamChunk(
                type="done",
                message_id=message_id,
                conversation_id=conv.id,
                provider=provider_used,
                model=model_used,
                metadata={"total_tokens": total_tokens},
            )
            yield f"data: {done_chunk.model_dump_json()}\n\n"

        # Persist the complete assistant message
        full_content = "".join(content_buffer)
        from database import get_db_session
        async with get_db_session() as save_db:
            _msg_repo  = MessageRepository(save_db)
            _conv_repo = ConversationRepository(save_db)
            assistant_msg = Message(
                id=message_id,
                conversation_id=conv.id,
                role="assistant",
                content=full_content,
                provider=provider_used,
                model=model_used,
                total_tokens=total_tokens,
                device_id=device_id,
            )
            await _msg_repo.create(assistant_msg)
            await _conv_repo.increment_message_count(conv.id, total_tokens)

            await get_event_bus().publish(AIResponseStreamingEvent(
                conversation_id=conv.id,
                message_id=message_id,
                provider=provider_used,
                model=model_used,
            ))

        await audit_service.log_ai_request(
            provider_used or "unknown", model_used or "unknown",
            conv.id, total_tokens, device_id
        )

    except NoAvailableProviderError:
        # Give the user a clear, actionable error message
        error_msg = (
            "No AI provider is available. "
            "Please configure at least one provider in backend/.env:\n"
            "  • GEMINI_API_KEY=your_key   (Google Gemini)\n"
            "  • OPENAI_API_KEY=your_key   (OpenAI GPT)\n"
            "  • CLAUDE_API_KEY=your_key   (Anthropic Claude)\n"
            "  • Or run: ollama serve      (local Ollama — free)"
        )
        logger.warning("no_provider_available", conversation_id=conv.id)
        error_chunk = StreamChunk(
            type="error",
            content=error_msg,
            message_id=message_id,
            conversation_id=conv.id,
        )
        yield f"data: {error_chunk.model_dump_json()}\n\n"

    except Exception as exc:
        logger.error("stream_error", error=str(exc), tb=traceback.format_exc())
        error_chunk = StreamChunk(
            type="error",
            content=f"Generation error: {exc}",
            message_id=message_id,
            conversation_id=conv.id,
        )
        yield f"data: {error_chunk.model_dump_json()}\n\n"
