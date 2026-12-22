"""Exercise retries after CMake has entered launch preparation."""

import asyncio
from dataclasses import replace
import time

import pytest
from mcp import Client

from forgemcp.cmake.profiles import ProfileDefinition
from forgemcp.resources.os_resources import HostSample
from forgemcp.resources.policy import GIB, default_policy
from forgemcp.resources.portable import PortablePlatform
from forgemcp.resources.service import Permit, ResourceService
from tests.cmake.conftest import server, write_generation


@pytest.mark.anyio
@pytest.mark.parametrize("kind", ["configure", "build", "test"])
async def test_late_pressure_releases_cmake_lock_and_replans(setup, kind, monkeypatch):
    """Rebook a smaller plan after losing memory during native preparation."""
    resources = ResourceService(default_policy("manage"), PortablePlatform())
    host = HostSample(time.monotonic(), 32 * GIB, 24 * GIB, 8, 0, GIB, None)
    resources.host = host
    setup.service.resources = resources
    setup.service.definitions = (ProfileDefinition(name="debug", configuration="Debug"),)
    if kind != "configure":
        write_generation(setup)
    operation = getattr(setup, kind)
    timers = []
    prepare = Permit.prepare

    async def lose_memory(permit, stack, environment):
        """Invalidate only the first permit after its native group has been created."""
        timers.append(permit.admission_timer.when())
        group = await prepare(permit, stack, environment)
        if len(timers) == 1:
            resources.host = replace(host, available_bytes=0)
        return group

    async def execute(*_args, permit, **_kwargs):
        """Use the real permit lifetime without starting a compiler."""
        async with permit.launch(41, {}):
            assert permit.admission_timer is None
            if kind == "configure":
                write_generation(setup)
            return operation.return_value

    monkeypatch.setattr(Permit, "prepare", lose_memory)
    operation.side_effect = execute
    async with Client(server(setup.service)) as client, asyncio.timeout(3):
        pending = asyncio.create_task(client.call_tool(f"cmake_{kind}", {}))
        while not resources.trim_until:
            await asyncio.sleep(0)
        assert not setup.service.operation_lock.locked()
        assert not resources.bookings and not resources.recent
        resources.host = replace(host, available_bytes=5 * GIB)
        resources.publish()
        response = await pending
    assert not response.is_error, response.content
    assert response.structured_content["result"][0]["error"] is None
    assert len(timers) == 2 and timers[0] == timers[1]
    assert not resources.bookings and len(resources.recent) == 1
    if kind != "configure":
        initial, retry = operation.await_args_list
        assert initial.kwargs["permit"].plan.initial_workers > retry.kwargs["permit"].workers


@pytest.mark.anyio
async def test_last_deferral_survives_lock_reacquisition_timeout(setup):
    """Preserve the most recent refusal while a different owner keeps the lock."""
    policy = replace(default_policy("manage"), wait_seconds=.25)
    resources = ResourceService(policy, PortablePlatform())
    setup.service.resources = resources
    setup.service.definitions = (ProfileDefinition(name="blocked"),)
    async with asyncio.timeout(3):
        pending = asyncio.create_task(setup.service.configure())
        while not resources.trim_until:
            await asyncio.sleep(0)
        async with setup.service.operation_lock:
            resources.publish()
            result = (await pending)[0]
            assert setup.service.operation_lock.locked()
    assert result.process_id is None and not resources.bookings
    assert "timed out" in result.error and "(stale)" in result.error
    assert "fresh sample" in result.error and "No process started" in result.error
    setup.configure.assert_not_awaited()
