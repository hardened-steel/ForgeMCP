"""Workspace observer lifecycle and immutable result resources."""

import asyncio
import json

import pytest
from mcp import Client
from mcp.server import MCPServer
from mcp.server.apps import Apps
from mcp.shared.exceptions import MCPError
from mcp.types import ResourceTemplateReference
from pydantic import TypeAdapter

from forgemcp.completion import Complete
from forgemcp.workspace.errors import WorkspaceError
from forgemcp.workspace.path import WorkspacePath
from forgemcp.workspace.service import ResultProvider, WorkspaceService


@pytest.fixture
def anyio_backend():
    """Run async tests on the asyncio backend used by the process and LSP services."""
    return "asyncio"


@pytest.fixture(name="setup")
def workspace_setup(cpp_acceptance_project):
    """Mount an isolated workspace service and its immutable result resources for provider tests."""
    workspace = WorkspaceService(cpp_acceptance_project)
    apps = Apps()
    mcp = MCPServer("providers", extensions=[apps])
    complete = Complete()
    workspace.register(mcp, apps, complete)
    for binding in apps.tools():
        mcp.add_tool(binding.fn, meta=binding.meta, **binding.kwargs)
    complete.register(mcp)
    return workspace, mcp


@pytest.mark.parametrize(
    "value",
    [
        "",
        ".",
        "../a",
        "./../a",
        "/absolute",
        "C:/absolute",
        "C:relative",
        "//server/share",
        "a\\b",
        "a\0b",
        "a//b",
        "a//",
        ".//",
        "././a",
        "project//",
        "storage//",
        "project/a//",
        "project/a/./b",
        "project/../a",
        "storage/C:/a",
        "project/a\\b",
        "root/relative",
        "root/C:/SDK/../header.h",
        "root/C:/SDK/header.h/",
    ],
)
def test_qualified_path_rejects_ambiguous_or_escaping_values(value):
    """Verify qualified paths reject ambiguous syntax and traversal outside their area."""
    with pytest.raises(ValueError):
        WorkspacePath(value)


@pytest.mark.parametrize(
    "value",
    [
        "project/",
        "storage/build/debug",
        "root/C:/SDK/header.h",
        "root//usr/include/header.h",
    ],
)
def test_qualified_path_is_a_json_string(value):
    """Verify qualified paths serialize and validate as inline JSON strings."""
    adapter = TypeAdapter(WorkspacePath)
    assert json.loads(adapter.dump_json(WorkspacePath(value))) == value
    assert adapter.json_schema()["type"] == "string"
    assert WorkspacePath("project/").relative == "."


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("./", "project/"),
        ("./src/math.cpp", "project/src/math.cpp"),
        ("./src/", "project/src"),
        ("some-dir/file.cpp", "project/some-dir/file.cpp"),
        ("src/", "project/src"),
        ("README.md", "project/README.md"),
        ("project", "project/project"),
        ("./storage/build/", "project/storage/build"),
        ("./root/file", "project/root/file"),
        ("project/src/", "project/src"),
        ("storage/build/debug/", "storage/build/debug"),
        ("project/", "project/"),
        ("storage/", "storage/"),
        ("root/C:/SDK/header.h", "root/C:/SDK/header.h"),
        ("root//usr/include/header.h", "root//usr/include/header.h"),
    ],
)
def test_workspace_path_normalizes_input_and_json(value, expected):
    """Verify shorthand paths store and serialize the same canonical value through Pydantic."""
    path = WorkspacePath(value)
    adapter = TypeAdapter(WorkspacePath)
    assert path == expected
    assert adapter.validate_python(value) == path
    assert adapter.validate_json(json.dumps(value)) == path
    assert json.loads(adapter.dump_json(path)) == expected
    assert WorkspacePath(path) == path


@pytest.mark.anyio
@pytest.mark.parametrize("path", ["project/src/", "./src/", "src/"])
async def test_find_files_accepts_project_relative_directory_paths(request, path):
    """Verify MCP input validation accepts directory aliases and returns qualified file paths."""
    _, mcp = request.getfixturevalue("setup")
    async with Client(mcp) as client:
        result = await client.call_tool(
            "workspace_find_files",
            {"path": path, "pattern": "*.cpp"},
        )
        assert not result.is_error
        assert result.structured_content["paths"] == [
            "project/src/hierarchy.cpp",
            "project/src/math.cpp",
        ]
        read = await client.call_tool(
            "workspace_read_file",
            {"path": "./src/math.cpp"},
        )
        assert not read.is_error
        assert read.structured_content["path"] == "project/src/math.cpp"


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("tool", "arguments", "details"),
    [
        (
            "workspace_list",
            {"depth": 0},
            ("depth=0", ">= 1", "null"),
        ),
        (
            "workspace_read_file",
            {"path": "project/README.md", "start_line": 4, "end_line": 2},
            ("end_line=2", "start_line=4", "null"),
        ),
        (
            "workspace_read_file",
            {"path": "project/src/../README.md"},
            ("path", "'..'", "project/src/main.cpp"),
        ),
        (
            "workspace_write_file",
            {"path": "root/C:/SDK/header.h", "text": "unused"},
            ("path='root/C:/SDK/header.h'", "project/ or storage/", "forbidden"),
        ),
        (
            "workspace_move",
            {"source": "project/README.md", "destination": "storage/moved.md"},
            ("source='project/README.md'", "destination='storage/moved.md'", "both"),
        ),
        (
            "workspace_edit_file",
            {"path": "project/README.md", "old_text": "", "new_text": "unused"},
            ("old_text=''", "project/README.md", "workspace_read_file"),
        ),
    ],
)
async def test_tool_error_contract_names_argument_and_recovery(request, tool, arguments, details):
    """Expose actionable expected errors through the SDK without changing project contents."""
    workspace, mcp = request.getfixturevalue("setup")
    original = (workspace.root / "README.md").read_bytes()
    async with Client(mcp) as client:
        response = await client.call_tool(tool, arguments)
    assert response.is_error
    message = response.content[0].text
    assert all(detail in message for detail in details), message
    assert (workspace.root / "README.md").read_bytes() == original


@pytest.mark.anyio
async def test_missing_snapshot_error_identifies_link_and_session(request):
    """Explain missing immutable resources without suggesting a repeated mutation."""
    _, mcp = request.getfixturevalue("setup")
    result_id = "a" * 32
    async with Client(mcp) as client:
        with pytest.raises(MCPError) as caught:
            await client.read_resource(
                f"forgemcp://workspace/results/{result_id}/missing.json"
            )
    message = str(caught.value)
    assert result_id in message
    assert "missing.json" in message
    assert "current tool result" in message
    assert "restarts" in message


@pytest.mark.anyio
async def test_context_and_immutable_resource_belong_to_one_call(setup):
    """Verify provider context and immutable resources stay bound to one copied tool result."""
    workspace, mcp = setup
    calls = []
    token = object()

    class Provider(ResultProvider[object]):
        """A provider that captures call context and publishes an immutable JSON resource."""

        async def before_workspace_write_file(self, call_id, path, text):
            """Capture the call arguments before file creation and return the shared context
            token.
            """
            calls.append((call_id, path, text))
            assert not workspace.resolve_workspace_path(path).exists()
            return token

        async def after_workspace_write_file(self, call_id, context, result):
            """Validate the context and saved file, mutate the copied result, and publish a
            resource.
            """
            assert context is token and call_id == calls[0][0]
            assert result.action == "created"
            assert workspace.resolve_workspace_path(result.path).read_text() == "original"
            result.lines_added = 999  # A provider cannot mutate the actual result.
            return workspace.save_result_resource(
                call_id,
                "example",
                "application/json",
                '{"saved":true}',
            )

    workspace.register_provider("example", Provider())
    async with Client(mcp) as client:
        response = await client.call_tool(
            "workspace_write_file",
            {"path": "project/provider.txt", "text": "original"},
        )
        assert not response.is_error
        assert response.structured_content["lines_added"] == 1
        link = response.structured_content["resources"]["example"]
        assert link["mime_type"] == "application/json"
        first = (await client.read_resource(link["uri"])).contents[0].text
        workspace.resolve_path("provider.txt").write_text("later change")
        assert (await client.read_resource(link["uri"])).contents[0].text == first
        assert json.loads(first) == {"saved": True}
        assert len(calls) == 1
        with pytest.raises(MCPError):
            await client.read_resource(link["uri"].replace("example.json", "missing.json"))
    with pytest.raises(WorkspaceError, match="already saved"):
        workspace.save_result_resource(calls[0][0], "example", "text/markdown", "replacement")


@pytest.mark.anyio
async def test_opt_out_and_provider_failures_preserve_successful_operation(setup):
    """Verify opting out and failing provider hooks do not change a successful file operation."""
    workspace, mcp = setup
    after_calls = []
    saved = asyncio.Event()
    resume = asyncio.Event()

    class OptOut(ResultProvider):
        """A provider whose inherited before hook opts out of the invocation."""

        async def after_workspace_write_file(self, *args):
            """Record an unexpected after hook call for an opted-out provider."""
            after_calls.append("optout")

    class BrokenBefore(ResultProvider):
        """A provider that fails before the underlying write."""

        async def before_workspace_write_file(self, *args, **kwargs):
            """Raise a private before-hook failure to test provider isolation."""
            raise RuntimeError("private before failure")

    class BrokenAfter(ResultProvider[bool]):
        """A participating provider that fails after saving a result resource."""

        async def before_workspace_write_file(self, *args, **kwargs):
            """Return a false-valued context that still participates in the call."""
            return False  # Only None opts out.

        async def after_workspace_write_file(self, call_id, context, result):
            """Record context, save a resource, and raise a private after-hook failure."""
            after_calls.append(context)
            workspace.save_result_resource(call_id, "after", "application/json", "{}")
            saved.set()
            await resume.wait()
            raise RuntimeError("private after failure")

    workspace.register_provider("optout", OptOut())
    workspace.register_provider("before", BrokenBefore())
    workspace.register_provider("after", BrokenAfter())
    async with Client(mcp) as client, asyncio.timeout(5), asyncio.TaskGroup() as group:
        write = group.create_task(
            client.call_tool(
                "workspace_write_file",
                {"path": "project/ok.txt", "text": "ok"},
            ),
        )
        await saved.wait()
        catalog = await client.complete(
            ResourceTemplateReference(uri=workspace.RESULT_JSON_URI),
            {"name": "result_id", "value": ""},
        )
        assert not catalog.completion.values
        assert not workspace.result_resources
        resume.set()
        response = await write
    assert not response.is_error
    assert response.structured_content["resources"] == {}
    assert workspace.resolve_path("ok.txt").read_text() == "ok"
    assert not workspace.result_resources
    assert not workspace.pending_resources
    assert after_calls == [False]


@pytest.mark.anyio
async def test_failed_tool_calls_error_and_keeps_original_file(setup):
    """Verify a failed edit calls provider cleanup and preserves both file and resource state."""
    workspace, mcp = setup
    workspace.resolve_path("edit.txt").write_text("original")
    errors = []

    class Provider(ResultProvider[str]):
        """A provider recording cleanup for a deliberately failed edit."""

        async def before_workspace_edit_file(
            self,
            call_id,
            path,
            old_text,
            new_text,
            replace_all,
        ):
            """Validate exact edit arguments and return a cleanup context."""
            assert (old_text, new_text, replace_all) == ("missing", "new", False)
            return "context"

        async def after_workspace_edit_file(self, *args):
            """Fail if a rejected edit incorrectly reaches its success hook."""
            pytest.fail("A failed operation must not call after")

        async def error(self, call_id, context):
            """Record the failed call's identifier and participating context."""
            errors.append((call_id, context))

    workspace.register_provider("observer", Provider())
    async with Client(mcp) as client:
        response = await client.call_tool(
            "workspace_edit_file",
            {"path": "project/edit.txt", "old_text": "missing", "new_text": "new"},
        )
    assert response.is_error
    assert len(errors) == 1 and errors[0][1] == "context"
    assert workspace.resolve_path("edit.txt").read_text() == "original"
    assert not workspace.result_resources


@pytest.mark.anyio
async def test_providers_run_in_parallel_and_share_call_id(setup):
    """Verify before and after hooks overlap and share the same invocation identifier."""
    workspace, mcp = setup
    before = [asyncio.Event(), asyncio.Event()]
    after = [asyncio.Event(), asyncio.Event()]
    ids = {}

    class Provider(ResultProvider[int]):
        """A barrier-based provider that proves hooks execute concurrently."""

        def __init__(self, index):
            """Retain the provider's index in the paired barrier state."""
            self.index = index

        async def before_workspace_mkdir(self, call_id, path):
            """Record the shared call ID and wait for the other provider's before hook."""
            ids[self.index] = call_id
            before[self.index].set()
            await before[1 - self.index].wait()
            return self.index

        async def after_workspace_mkdir(self, call_id, context, result):
            """Validate context and wait for the other provider's after hook."""
            assert context == self.index and call_id == ids[self.index]
            after[self.index].set()
            await after[1 - self.index].wait()

    for index in range(2):
        workspace.register_provider(f"p{index}", Provider(index), tools=("workspace_mkdir",))
    async with Client(mcp) as client:
        response = await asyncio.wait_for(
            client.call_tool("workspace_mkdir", {"path": "project/parallel"}),
            timeout=5,
        )
        read = await client.call_tool("workspace_read_file", {"path": "project/README.md"})
    assert not response.is_error and not read.is_error
    assert len(ids) == 2 and ids[0] == ids[1] and len(ids[0]) == 32
    assert all(event.is_set() for event in after)


@pytest.mark.anyio
async def test_lock_serializes_tasks_and_allows_nested_delegation(setup):
    """Verify workspace locking serializes tasks while allowing reentry by the owning task."""
    workspace, _ = setup
    entered = asyncio.Event()

    async def other_operation():
        """Mark entry only after acquiring the serialized workspace operation context."""
        async with workspace.serialized_operation():
            entered.set()

    async with workspace.serialized_operation():
        async with workspace.serialized_operation():
            assert workspace.operation_lock.locked()
        task = asyncio.create_task(other_operation())
        await asyncio.sleep(0)
        assert not entered.is_set()
    await asyncio.wait_for(task, timeout=5)
    assert entered.is_set() and workspace.operation_owner is None


@pytest.mark.anyio
async def test_readers_share_access_until_a_writer_queues(setup):
    """Keep delegated reads reentrant and prevent a later reader overtaking a writer."""
    workspace, mcp = setup
    async with Client(mcp) as client, asyncio.timeout(5), asyncio.TaskGroup() as group:
        async with workspace.read_operation():
            calls = [
                client.call_tool("workspace_list", {}),
                client.call_tool("workspace_file_info", {"path": "README.md"}),
                client.call_tool("workspace_read_file", {"path": "README.md"}),
                client.call_tool("workspace_find_files", {"pattern": "*.hpp"}),
                client.call_tool("workspace_text_search", {"query": "fixture"}),
            ]
            results = await asyncio.gather(*calls)
            assert all(not result.is_error for result in results)
            writer = group.create_task(
                client.call_tool("workspace_write_file", {"path": "README.md", "text": "new"}),
            )
            while not workspace.operation_lock.locked():
                await asyncio.sleep(0)
            later = group.create_task(
                client.call_tool("workspace_read_file", {"path": "README.md"}),
            )
            async with workspace.read_operation():
                assert not writer.done()
            with pytest.raises(RuntimeError, match="upgrade"):
                async with workspace.serialized_operation():
                    pytest.fail("A reader cannot upgrade its own access")
        assert not (await writer).is_error
        assert (await later).structured_content["text"] == "new"
    assert not workspace.readers


@pytest.mark.anyio
async def test_cancelled_writer_reopens_admission_and_cancelled_reader_drains(setup):
    """Release both sides of the reader/writer handoff on cancellation."""
    workspace, mcp = setup
    admitted = asyncio.Event()

    async def hold_read():
        """Stay inside a shared operation until the test cancels this reader."""
        async with workspace.read_operation():
            admitted.set()
            await asyncio.Event().wait()

    async with Client(mcp) as client, asyncio.timeout(5), asyncio.TaskGroup() as group:
        reader = group.create_task(hold_read())
        await admitted.wait()
        writer = group.create_task(client.call_tool("workspace_mkdir", {"path": "cancelled"}))
        while not workspace.operation_lock.locked():
            await asyncio.sleep(0)
        writer.cancel()
        with pytest.raises(asyncio.CancelledError):
            await writer
        assert not (workspace.root / "cancelled").exists()
        assert not (await client.call_tool("workspace_list", {})).is_error
        reader.cancel()
        async with workspace.serialized_operation():
            assert not workspace.readers


@pytest.mark.anyio
async def test_snapshots_and_completions_bypass_active_mutation(setup):
    """Read immutable JSON, Markdown and their completion catalogs during a write."""
    workspace, mcp = setup
    workspace.register_provider("saved", ResultProvider())
    async with Client(mcp) as client, asyncio.timeout(5):
        for uri, mime, text, identifier in (
            (workspace.RESULT_JSON_URI, "application/json", "{}", "a" * 32),
            (workspace.RESULT_MARKDOWN_URI, "text/markdown", "# Saved", "b" * 32),
        ):
            link = workspace.save_result_resource(identifier, "saved", mime, text)
            async with workspace.serialized_operation():
                resource, ids, names = await asyncio.gather(
                    client.read_resource(link),
                    client.complete(
                        ResourceTemplateReference(uri=uri),
                        {"name": "result_id", "value": identifier[0]},
                    ),
                    client.complete(
                        ResourceTemplateReference(uri=uri),
                        {"name": "name", "value": "s"},
                        context_arguments={"result_id": identifier},
                    ),
                )
                assert resource.contents[0].text == text
                assert ids.completion.values == [identifier]
                assert names.completion.values == ["saved"]
