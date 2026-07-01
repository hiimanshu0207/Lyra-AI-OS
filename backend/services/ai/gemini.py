"""
Lyra AI OS — Gemini AI Provider
Implements Google Gemini 1.5 Flash/Pro with streaming via google-generativeai SDK.
"""
from __future__ import annotations

import time
from collections.abc import AsyncGenerator
from typing import Any

import google.generativeai as genai
from google.api_core.exceptions import GoogleAPIError, PermissionDenied, ResourceExhausted
from google.generativeai.types import GenerationConfig

from config import get_settings
from core.exceptions import AIProviderAuthError, AIProviderUnavailableError
from core.logging import get_logger
from services.ai.base import (
    AIMessage,
    AIProvider,
    AIResponse,
    AIStreamChunk,
    MessageRole,
    ProviderHealth,
)

logger = get_logger(__name__)


class GeminiProvider(AIProvider):
    """Google Gemini provider with Flash/Pro model support."""

    def __init__(self) -> None:
        self._settings = get_settings()
        self._client: genai.GenerativeModel | None = None
        self._configured = False
        self._initialize()

    def _initialize(self) -> None:
        api_key = self._settings.gemini_api_key
        if not api_key:
            logger.warning("gemini_not_configured", reason="GEMINI_API_KEY not set")
            return
        try:
            genai.configure(api_key=api_key)
            self._configured = True
            logger.info("gemini_initialized", model=self.default_model)
        except Exception as exc:
            logger.error("gemini_init_failed", error=str(exc))

    @property
    def name(self) -> str:
        return "gemini"

    @property
    def default_model(self) -> str:
        return self._settings.gemini_model_flash

    @property
    def is_configured(self) -> bool:
        return self._configured

    def list_models(self) -> list[str]:
        return [
            self._settings.gemini_model_flash,
            self._settings.gemini_model_pro,
            "gemini-2.5-flash-preview-05-20",
            "gemini-2.5-pro-preview-05-06",
        ]

    def _build_model(
        self,
        model: str | None,
        system_prompt: str | None,
        temperature: float | None,
        max_tokens: int | None,
        tools: list[dict[str, Any]] | None = None,
    ) -> genai.GenerativeModel:
        gen_config = GenerationConfig(
            temperature=temperature if temperature is not None else 1.0,
            max_output_tokens=max_tokens or 8192,
        )
        gemini_tools = self._tools_to_gemini(tools) if tools else None
        return genai.GenerativeModel(
            model_name=model or self.default_model,
            system_instruction=system_prompt,
            generation_config=gen_config,
            tools=gemini_tools,
        )

    def _tools_to_gemini(self, tools: list[dict[str, Any]]) -> list[Any]:
        """Convert our flat function-declaration dicts into a Gemini Tool object."""
        try:
            from google.generativeai import protos
            fn_declarations = []
            for fn in tools:
                params = fn.get("parameters")
                if params:
                    # Build Schema for each property
                    # Note: protos.Schema does NOT support 'required' in this SDK version
                    props = {}
                    for pname, pspec in params.get("properties", {}).items():
                        type_str = pspec.get("type", "STRING")
                        type_enum = getattr(protos.Type, type_str, protos.Type.STRING)
                        props[pname] = protos.Schema(type=type_enum)
                    schema = protos.Schema(
                        type=protos.Type.OBJECT,
                        properties=props,
                    )
                    fn_decl = protos.FunctionDeclaration(
                        name=fn["name"],
                        description=fn.get("description", ""),
                        parameters=schema,
                    )
                else:
                    fn_decl = protos.FunctionDeclaration(
                        name=fn["name"],
                        description=fn.get("description", ""),
                    )
                fn_declarations.append(fn_decl)
            return [protos.Tool(function_declarations=fn_declarations)]
        except Exception as exc:
            logger.warning("tools_to_gemini_failed", error=str(exc))
            return []

    def _messages_to_gemini(
        self, messages: list[AIMessage]
    ) -> list[dict[str, Any]]:
        """Convert universal AIMessage list to Gemini content format."""
        gemini_messages = []
        for msg in messages:
            if msg.role == MessageRole.SYSTEM:
                continue  # System prompt handled via system_instruction
            role = "model" if msg.role == MessageRole.ASSISTANT else "user"
            gemini_messages.append({"role": role, "parts": [msg.content]})
        return gemini_messages

    async def stream_chat(
        self,
        messages: list[AIMessage],
        model: str | None = None,
        system_prompt: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        tools: list[dict[str, Any]] | None = None,
    ) -> AsyncGenerator[AIStreamChunk, None]:
        if not self._configured:
            raise AIProviderAuthError(self.name)

        gemini_model = self._build_model(model, system_prompt, temperature, max_tokens, tools)
        history = self._messages_to_gemini(messages[:-1])  # All but last
        last_msg = messages[-1].content if messages else ""

        chat = gemini_model.start_chat(history=history)

        try:
            if tools:
                # Gemini streaming + function calling raises 'whichOneof' in this SDK.
                # Use non-streaming so function_call parts are parsed correctly.
                response = await chat.send_message_async(last_msg, stream=False)
                prompt_tokens = 0
                completion_tokens = 0
                collected_tool_calls: list[dict[str, Any]] = []

                for part in response.candidates[0].content.parts:
                    try:
                        if part.function_call.name:
                            fc = part.function_call
                            collected_tool_calls.append({
                                "name": fc.name,
                                "args": dict(fc.args),
                            })
                            logger.info(
                                "gemini_function_call_detected",
                                fn=fc.name,
                                args=dict(fc.args),
                            )
                    except AttributeError:
                        # Text part
                        if part.text:
                            yield AIStreamChunk(content=part.text)
                            completion_tokens += len(part.text.split())

                try:
                    usage = response.usage_metadata
                    if usage:
                        prompt_tokens = usage.prompt_token_count or 0
                        completion_tokens = usage.candidates_token_count or completion_tokens
                except Exception:
                    pass

                finish_reason = "tool_calls" if collected_tool_calls else "stop"
                yield AIStreamChunk(
                    is_final=True,
                    finish_reason=finish_reason,
                    tool_calls=collected_tool_calls,
                    usage={
                        "prompt_tokens": prompt_tokens,
                        "completion_tokens": completion_tokens,
                        "total_tokens": prompt_tokens + completion_tokens,
                    },
                )

            else:
                # No tools — use true streaming for low-latency text
                response = await chat.send_message_async(last_msg, stream=True)
                prompt_tokens = 0
                completion_tokens = 0

                async for chunk in response:
                    if chunk.text:
                        yield AIStreamChunk(content=chunk.text)
                        completion_tokens += len(chunk.text.split())

                usage = response.usage_metadata
                if usage:
                    prompt_tokens = usage.prompt_token_count or 0
                    completion_tokens = usage.candidates_token_count or completion_tokens

                yield AIStreamChunk(
                    is_final=True,
                    finish_reason="stop",
                    usage={
                        "prompt_tokens": prompt_tokens,
                        "completion_tokens": completion_tokens,
                        "total_tokens": prompt_tokens + completion_tokens,
                    },
                )


        except PermissionDenied as exc:
            raise AIProviderAuthError(self.name) from exc
        except ResourceExhausted as exc:
            raise AIProviderUnavailableError(self.name, "Rate limit exceeded") from exc
        except GoogleAPIError as exc:
            raise AIProviderUnavailableError(self.name, str(exc)) from exc

    async def complete(
        self,
        messages: list[AIMessage],
        model: str | None = None,
        system_prompt: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        tools: list[dict[str, Any]] | None = None,
    ) -> AIResponse:
        if not self._configured:
            raise AIProviderAuthError(self.name)

        start = time.perf_counter()
        gemini_model = self._build_model(model, system_prompt, temperature, max_tokens)
        history = self._messages_to_gemini(messages[:-1])
        last_msg = messages[-1].content if messages else ""
        chat = gemini_model.start_chat(history=history)

        try:
            response = await chat.send_message_async(last_msg, stream=False)
            latency_ms = (time.perf_counter() - start) * 1000

            usage = response.usage_metadata
            prompt_tokens = getattr(usage, "prompt_token_count", 0) or 0
            completion_tokens = getattr(usage, "candidates_token_count", 0) or 0

            return AIResponse(
                content=response.text,
                provider=self.name,
                model=model or self.default_model,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=prompt_tokens + completion_tokens,
                latency_ms=latency_ms,
                raw_response=response,
            )
        except PermissionDenied as exc:
            raise AIProviderAuthError(self.name) from exc
        except ResourceExhausted as exc:
            raise AIProviderUnavailableError(self.name, "Rate limit exceeded") from exc
        except GoogleAPIError as exc:
            raise AIProviderUnavailableError(self.name, str(exc)) from exc

    async def health_check(self) -> ProviderHealth:
        if not self._configured:
            return ProviderHealth(
                provider_name=self.name,
                is_available=False,
                is_configured=False,
                error="API key not configured",
                models=self.list_models(),
            )
        start = time.perf_counter()
        try:
            model = genai.GenerativeModel(self.default_model)
            await model.generate_content_async("ping")
            latency_ms = (time.perf_counter() - start) * 1000
            return ProviderHealth(
                provider_name=self.name,
                is_available=True,
                is_configured=True,
                latency_ms=latency_ms,
                models=self.list_models(),
            )
        except Exception as exc:
            return ProviderHealth(
                provider_name=self.name,
                is_available=False,
                is_configured=True,
                error=str(exc),
                models=self.list_models(),
            )
