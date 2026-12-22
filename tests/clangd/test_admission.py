"""Check managed session admission across clangd analysis waves."""

import asyncio
from dataclasses import replace

import pytest
from mcp import Client

from forgemcp.resources.service import Permit
from tests.clangd import test_service

clangd_setup = test_service.clangd_setup


@pytest.mark.anyio
@pytest.mark.parametrize("setup", ["manage"], indirect=True)
async def test_clangd_waits_before_and_after_reservation_across_waves(setup, monkeypatch):
    """Share one deadline through a stale sample and late pressure in the first wave."""
    resources = setup.service.resources
    host = resources.host
    resources.host = None
    deadlines = []
    prepare = Permit.prepare

    async def lose_memory(permit, stack, environment):
        """Invalidate the first plan before handing a process to the LSP session."""
        deadlines.append(permit.admission_timer.when())
        group = await prepare(permit, stack, environment)
        if len(deadlines) == 1:
            resources.host = replace(host, available_bytes=0)
        return group

    monkeypatch.setattr(Permit, "prepare", lose_memory)
    async with Client(setup.server) as client, asyncio.timeout(3):
        pending = asyncio.create_task(
            client.call_tool("clangd_diagnostics", {"path": "src/math.cpp"}),
        )
        while not resources.trim_until:
            await asyncio.sleep(0)
        assert not resources.bookings and not setup.peers
        resources.host = host
        resources.publish()
        while not deadlines or resources.bookings:
            await asyncio.sleep(0)
        assert not resources.recent
        resources.host = host
        resources.publish()
        result = await pending
    assert not result.is_error, result.content
    assert len(deadlines) == 3 and len(set(deadlines)) == 1
    assert [len(test_service.opened_documents(peer)) for peer in setup.peers] == [1, 1]
    async with setup.service.lock:
        state = resources.snapshot()
        assert [item.key for item in (*state.recent, *state.active)] == ["debug", "release"]
        assert len(resources.bookings) == len(setup.service.sessions)


@pytest.mark.anyio
@pytest.mark.parametrize("setup", ["manage"], indirect=True)
async def test_analysis_timeout_still_bounds_admission(setup):
    """Stop a capacity wait at the caller's shorter timeout and release the analysis lock."""
    resources = setup.service.resources
    resources.host = None
    async with Client(setup.server) as client:
        result = await client.call_tool(
            "clangd_diagnostics",
            {"path": "src/math.cpp", "timeout": .04},
        )
    assert result.is_error and "timeout=0.04" in result.content[0].text
    assert not resources.bookings and not setup.peers and not setup.service.lock.locked()
