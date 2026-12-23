"""Retain tool calls, progress, resource access and server logs for the admin panel."""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
from datetime import datetime, timezone
import logging
from typing import Any, Literal
from uuid import uuid4

from mcp.server import (
    CallNext,
    HandlerResult,
    MethodHandler,
    MethodMiddleware,
    ServerRequestContext,
)
from mcp.shared.exceptions import MCPError
from mcp.types import (
    CallToolRequestParams,
    CallToolResult,
    InputRequiredResult,
    ListResourcesResult,
    ListResourceTemplatesResult,
    PaginatedRequestParams,
    ReadResourceRequestParams,
    Result,
)
from pydantic import BaseModel, Field

from forgemcp.progress import progress_collector


call_source: ContextVar[Literal["stdio", "admin"]] = ContextVar(
    "forgemcp_call_source",
    default="stdio",
)
bridge_request_id: ContextVar[str | int | None] = ContextVar(
    "forgemcp_admin_request_id",
    default=None,
)
snapshot_catalog: ContextVar[bool] = ContextVar("forgemcp_snapshot_catalog", default=False)


class ServerLog(logging.Handler):
    """Keep recent ForgeMCP lifecycle summaries without retaining raw logging records."""

    LIMIT = 500

    def __init__(self) -> None:
        """Start a bounded journal for one CLI instance."""
        super().__init__(level=logging.INFO)
        self.entries: deque[dict[str, str]] = deque(maxlen=self.LIMIT)

    def emit(self, record: logging.LogRecord) -> None:
        """Store only display fields, excluding exception details and record extras."""
        self.entries.append(
            {
                "timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
                "level": record.levelname,
                "logger": record.name,
                "message": record.getMessage()[:1024],
            }
        )

    def snapshot(self) -> list[dict[str, str]]:
        """Copy the current window in emission order under the handler lock."""
        with self.lock:
            return list(self.entries)


class CallProgress(BaseModel):
    """One progress update observed while a tool call was running."""

    value: float
    total: float | None = None
    message: str | None = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ToolCall(BaseModel):
    """A single SDK request, retaining its original result object in memory."""

    id: str = Field(default_factory=lambda: uuid4().hex)
    tool_name: str
    arguments: dict[str, Any]
    started_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    finished_at: datetime | None = None
    status: Literal[
        "running",
        "completed",
        "failed",
        "cancelled",
        "input_required",
    ] = "running"
    result: Any = None
    error: str | None = None
    progress: list[CallProgress] = Field(default_factory=list)
    source: Literal["stdio", "admin"] = "stdio"
    admin_request_id: str | int | None = None


class ResourceAccess(BaseModel):
    """Metadata for one resource or Skills request, without the response body."""

    id: str = Field(default_factory=lambda: uuid4().hex)
    kind: Literal["resource", "skill"]
    method: str
    uri: str | None
    source: Literal["stdio", "admin"]
    started_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    finished_at: datetime | None = None
    status: Literal["running", "completed", "failed", "cancelled", "input_required"] = "running"
    error_code: int | None = None


class MemoryHistory(MethodMiddleware):
    """Observe SDK requests without changing their execution or concurrency."""

    ACCESS_LIMIT = 500

    def __init__(self) -> None:
        """Share one coalescing change notification between both journals."""
        self.calls: dict[str, ToolCall] = {}
        self.accesses: deque[ResourceAccess] = deque(maxlen=self.ACCESS_LIMIT)
        self.version = 0
        self.changed = asyncio.Event()

    def list_calls(self) -> list[ToolCall]:
        """Return retained calls in their original admission order."""
        return list(self.calls.values())

    def get_call(self, call_id: str) -> ToolCall | None:
        """Return one retained invocation without replaying it."""
        return self.calls.get(call_id)

    def list_accesses(self) -> list[ResourceAccess]:
        """Return recent resource and Skills requests in admission order."""
        return list(self.accesses)

    def notify_changed(self) -> None:
        """Advance the journal version and wake the administration bridge."""
        self.version += 1
        self.changed.set()

    async def wait_for_change(self, after_version: int) -> int:
        """Wait until a newer journal version is available without retaining events."""
        while self.version <= after_version:
            self.changed.clear()
            if self.version > after_version:
                break
            await self.changed.wait()
        return self.version

    async def on_call_tool(
        self,
        ctx: ServerRequestContext[Any],
        params: CallToolRequestParams,
        call_next: MethodHandler[CallToolRequestParams, Result],
    ) -> Result:
        """Record a request and its terminal SDK result while preserving exceptions."""
        call = ToolCall(
            tool_name=params.name,
            arguments=deepcopy(params.arguments or {}),
            source=call_source.get(),
            admin_request_id=bridge_request_id.get(),
        )
        self.calls[call.id] = call
        self.notify_changed()

        def collect_progress(
            value: float,
            total: float | None,
            message: str | None,
        ) -> None:
            """Attach reported work to this invocation and coalesce bridge updates."""
            call.progress.append(CallProgress(value=value, total=total, message=message))
            self.notify_changed()

        token = progress_collector.set(collect_progress)
        try:
            result = await call_next(ctx, params)
            call.result = result
            if isinstance(result, InputRequiredResult):
                call.status = "input_required"
            elif isinstance(result, CallToolResult) and result.is_error:
                call.status = "failed"
            else:
                call.status = "completed"
            return result
        except asyncio.CancelledError:
            call.status = "cancelled"
            call.error = "Tool call was cancelled."
            raise
        except MCPError as error:
            call.status = "failed"
            call.error = str(error)
            raise
        except Exception:
            call.status = "failed"
            call.error = "Tool call failed unexpectedly."
            raise
        finally:
            progress_collector.reset(token)
            call.finished_at = datetime.now(timezone.utc)
            self.notify_changed()

    @contextmanager
    def record_access(self, method: str, uri: str | None = None) -> Iterator[ResourceAccess]:
        """Track an access without retaining query values, error payloads or file contents."""
        target = None
        if uri and uri.startswith(("forgemcp://", "ui://", "skill://")):
            path = uri.partition("?")[0].partition("#")[0]
            if "@" not in path.split("/", 3)[2]:
                target = path if len(path) <= 1024 else path[:1023] + "…"
        skill = method.startswith("skills/") or bool(uri and uri.startswith("skill://"))
        access = ResourceAccess(
            kind="skill" if skill else "resource",
            method=method,
            uri=target,
            source=call_source.get(),
        )
        self.accesses.append(access)
        self.notify_changed()
        try:
            yield access
            if access.status == "running":
                access.status = "completed"
        except asyncio.CancelledError:
            access.status = "cancelled"
            raise
        except Exception as error:
            access.status = "failed"
            if isinstance(error, MCPError):
                access.error_code = error.code
            raise
        finally:
            access.finished_at = datetime.now(timezone.utc)
            self.notify_changed()

    async def on_list_resources(
        self,
        ctx: ServerRequestContext[Any],
        params: PaginatedRequestParams,
        call_next: MethodHandler[PaginatedRequestParams, ListResourcesResult],
    ) -> ListResourcesResult:
        """Exclude the admin snapshot's own catalog refresh from activity."""
        if snapshot_catalog.get():
            return await call_next(ctx, params)
        with self.record_access(ctx.method):
            return await call_next(ctx, params)

    async def on_list_resource_templates(
        self,
        ctx: ServerRequestContext[Any],
        params: PaginatedRequestParams,
        call_next: MethodHandler[PaginatedRequestParams, ListResourceTemplatesResult],
    ) -> ListResourceTemplatesResult:
        """Observe explicit template discovery by MCP clients and the admin panel."""
        if snapshot_catalog.get():
            return await call_next(ctx, params)
        with self.record_access(ctx.method):
            return await call_next(ctx, params)

    async def on_read_resource(
        self,
        ctx: ServerRequestContext[Any],
        params: ReadResourceRequestParams,
        call_next: MethodHandler[ReadResourceRequestParams, Result],
    ) -> Result:
        """Record a file read once, including Skills accessed through core MCP."""
        with self.record_access(ctx.method, params.uri) as access:
            result = await call_next(ctx, params)
            if isinstance(result, InputRequiredResult):
                access.status = "input_required"
            return result

    async def observe_skills(
        self,
        ctx: ServerRequestContext[Any],
        call_next: CallNext,
    ) -> HandlerResult:
        """Cover the three Skills extension methods without an SDK MethodMiddleware hook."""
        if ctx.request_id is None or ctx.method not in (
            "skills/list",
            "skills/get",
            "resources/directory/read",
        ):
            return await call_next(ctx)
        uri = (ctx.params or {}).get("uri") if ctx.method != "skills/list" else None
        with self.record_access(ctx.method, uri if isinstance(uri, str) else None):
            return await call_next(ctx)
