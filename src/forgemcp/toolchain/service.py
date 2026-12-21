"""Toolset containers, consumer API, and read-only MCP inspection."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from typing import Annotated

from mcp.server import MCPServer
from mcp.server.apps import Apps
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ResourceNotFoundError, ToolError
from mcp.types import (
    CallToolResult,
    Completion,
    CompletionArgument,
    CompletionContext,
    PromptReference,
    ResourceTemplateReference,
    ToolAnnotations,
)
from pydantic import BaseModel

from forgemcp import markdown
from forgemcp.assets import IconFile, Widget
from forgemcp.completion import Complete
from forgemcp.diagnostics import available_values, display_value
from forgemcp.progress import progress
from forgemcp.process.service import ProcessService
from forgemcp.text import tool_result

from . import discovery
from .errors import ToolCommandError, ToolParserError, ToolsetNotFoundError
from .spec import ToolKind, Toolset, ToolSpec


class ToolsetSummary(BaseModel):
    """A toolset's public identity and available tool names."""

    id: str
    name: str
    tools: list[str]


class ToolDetails(BaseModel):
    """One executable's kind, absolute path, and optional queried version."""

    name: str
    kind: ToolKind
    path: str
    version: str | None


class ToolsetDetails(BaseModel):
    """A toolset identity and its per-executable public details."""

    id: str
    name: str
    tools: list[ToolDetails]


def render_text(result: list[ToolsetSummary] | ToolsetDetails) -> str:
    """Describe available tools and executable details without Markdown tables."""
    if isinstance(result, list):
        lines = [f"Found {len(result)} toolsets."]
        for item in result:
            lines.extend(
                [
                    "",
                    f"{item.name} ({item.id})",
                    f"  Tools: {', '.join(item.tools) if item.tools else 'No tools available'}",
                ]
            )
        return "\n".join(lines)
    lines = [f'Toolset "{result.name}" ({result.id}): {len(result.tools)} tools.']
    for tool in result.tools:
        lines.extend(
            [
                "",
                tool.name,
                f"  Kind: {tool.kind.value}",
                f"  Executable: {tool.path}",
                f"  Version: {tool.version if tool.version is not None else 'Unavailable'}",
            ]
        )
    return "\n".join(lines)


class ToolchainService:
    """Toolchain: independent sets of development executables and execution environments.

    Toolsets are discovered once at startup and may be incomplete or empty.
    No current or preferred toolset is selected; consumers bind an explicit ID.
    Executable paths are absolute; available versions are queried on demand.
    A missing version does not imply a missing executable. Toolset results omit
    execution environments.
    """

    WIDGET = Widget("assets/toolsets.html")
    ICON = IconFile("icons/toolchain.svg")
    LIST_URI = "forgemcp://toolsets"
    DETAILS_URI = "forgemcp://toolsets/{toolset_id}"
    MAX_VERSION_PROBES = 4

    def __init__(
        self,
        processes: ProcessService,
        definitions: Sequence[Sequence[str]] = (),
        *,
        progress_interval: float = 1.0,
    ) -> None:
        """Bind process execution and operator definitions with empty discovery state."""
        self.progress_interval = progress_interval
        self.processes = processes
        self.definitions = tuple(tuple(group) for group in definitions)
        self.toolsets: tuple[Toolset, ...] = ()
        self.initialized = False
        self.discovery_lock = asyncio.Lock()
        self.version_slots = asyncio.Semaphore(self.MAX_VERSION_PROBES)

    async def initialize(self) -> None:
        """Discover once and publish the complete collection atomically."""
        async with self.discovery_lock:
            if not self.initialized:
                toolsets = await discovery.discover(self.processes, self.definitions)
                self.toolsets = toolsets
                self.initialized = True

    def list_toolsets(self) -> tuple[Toolset, ...]:
        """Return the retained collection of independently discovered toolsets."""
        return self.toolsets

    def get_toolset(self, toolset_id: str) -> Toolset:
        """Find a toolset by stable ID or raise a domain error."""
        for toolset in self.toolsets:
            if toolset.id == toolset_id:
                return toolset
        raise ToolsetNotFoundError(
            f"Unknown toolset_id={display_value(toolset_id)}. "
            + available_values((item.id for item in self.toolsets), "toolsets_list()")
            + " Use an ID returned by that tool; toolsets are discovered at server startup."
        )

    def get_tool(self, toolset_id: str, tool_name: str) -> ToolSpec | None:
        """Return a named tool from the selected toolset, or None when absent."""
        return next(
            (
                tool
                for tool in self.get_toolset(toolset_id).tools
                if tool.name == tool_name
            ),
            None,
        )

    def register(self, mcp: MCPServer, apps: Apps, complete: Complete) -> None:
        """Register read-only toolset tools, Markdown resources, and ID completions."""
        icon = self.ICON.icon
        annotations = ToolAnnotations(
            read_only_hint=True,
            destructive_hint=False,
            idempotent_hint=True,
            open_world_hint=False,
        )

        async def read_tool(tool: ToolSpec) -> tuple[ToolDetails, str | None]:
            # Versions belong only to the current MCP response, never the spec.
            """Query an available version for this response while tolerating command and parser
            failures.
            """
            version = None
            warning = None
            if "version" in tool.methods:
                try:
                    async with self.version_slots:
                        version = await tool.methods["version"]()
                except (ToolCommandError, ToolParserError) as error:
                    explanation = (
                        "the version output was not recognized"
                        if isinstance(error, ToolParserError)
                        else "the version command could not complete"
                    )
                    warning = (
                        f"Version unavailable for {display_value(tool.name)}: {explanation}. "
                        "Call processes_overview() to inspect retained version-probe processes."
                    )
            else:
                warning = f"Version lookup is not implemented for {display_value(tool.name)}."
            return (
                ToolDetails(
                    name=tool.name,
                    kind=tool.kind,
                    path=str(tool.path),
                    version=version,
                ),
                warning,
            )

        async def read_tools(
            toolset: Toolset,
            ctx: Context | None = None,
        ) -> list[tuple[ToolDetails, str | None]]:
            """Report probes as they finish and return results in toolset order."""
            total = len(toolset.tools)
            if ctx is not None:
                report = progress(ctx, interval=self.progress_interval)
                await report(0, total=total, message="Reading tool versions")
            async with asyncio.TaskGroup() as group:
                tasks = [group.create_task(read_tool(tool)) for tool in toolset.tools]
                if ctx is not None:
                    for count, completed in enumerate(asyncio.as_completed(tasks), start=1):
                        detail, _ = await completed
                        await report(count, total=total, message=f"Read {detail.name}")
            return [task.result() for task in tasks]

        @apps.tool(resource_uri=self.WIDGET.uri, icons=[icon], annotations=annotations)
        async def toolsets_list(
            ctx: Context,
        ) -> Annotated[CallToolResult, list[ToolsetSummary]]:
            """List all discovered toolsets and the tools available in each."""
            report_progress = progress(ctx, interval=self.progress_interval)
            await report_progress(0, total=1, message="Reading toolsets")
            result = [
                ToolsetSummary(
                    id=item.id,
                    name=item.name,
                    tools=[tool.name for tool in item.tools],
                )
                for item in self.list_toolsets()
            ]
            await report_progress(1, total=1, message="Toolsets ready")
            return tool_result(result, render_text(result))

        @apps.tool(resource_uri=self.WIDGET.uri, icons=[icon], annotations=annotations)
        async def toolset_get(
            toolset_id: str,
            ctx: Context,
        ) -> Annotated[CallToolResult, ToolsetDetails]:
            """Read tool paths and kinds, querying available versions for this request."""
            try:
                toolset = self.get_toolset(toolset_id)
            except ToolsetNotFoundError as error:
                raise ToolError(str(error)) from error
            answers = await read_tools(toolset, ctx)
            details = [detail for detail, _ in answers]
            warnings = [warning for _, warning in answers if warning is not None]
            result = ToolsetDetails(id=toolset.id, name=toolset.name, tools=details)
            return tool_result(result, "\n".join([render_text(result), *warnings]))

        apps.add_html_resource(self.WIDGET.uri, self.WIDGET.content)

        @mcp.resource(self.LIST_URI, mime_type="text/markdown", icons=[icon])
        def toolsets() -> str:
            """Read a markdown summary of all discovered toolsets."""
            table = markdown.Table(["ID", "Name", "Tools"])
            for item in self.list_toolsets():
                table.add(
                    [item.id, item.name, ", ".join(tool.name for tool in item.tools)]
                )
            return markdown.Document([markdown.Heading("Toolsets"), table]).render()

        @mcp.resource(self.DETAILS_URI, mime_type="text/markdown", icons=[icon])
        async def toolset_details(toolset_id: str) -> str:
            """Read executable paths and query available versions of one toolset."""
            try:
                toolset = self.get_toolset(toolset_id)
            except ToolsetNotFoundError as error:
                raise ResourceNotFoundError(str(error)) from error
            table = markdown.Table(["Tool", "Kind", "Absolute path", "Version"])
            for detail, warning in await read_tools(toolset):
                table.add(
                    [
                        detail.name,
                        detail.kind.value,
                        detail.path,
                        detail.version or warning or "Unknown",
                    ]
                )
            return markdown.Document(
                [
                    markdown.Heading(toolset.name),
                    markdown.Paragraph(f"ID: {toolset.id}"),
                    table,
                ]
            ).render()

        async def toolset_completion(
            ref: PromptReference | ResourceTemplateReference,
            argument: CompletionArgument,
            context: CompletionContext | None,
        ) -> Completion | None:
            """Complete retained toolset IDs for the toolset details resource."""
            if (
                not isinstance(ref, ResourceTemplateReference)
                or ref.uri != self.DETAILS_URI
                or argument.name != "toolset_id"
            ):
                return None
            values = [
                item.id for item in self.toolsets if item.id.startswith(argument.value)
            ]
            return Completion(
                values=values[:100],
                total=len(values),
                has_more=len(values) > 100,
            )

        complete.add_completion(toolset_completion)
