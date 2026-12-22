"""Exercise common admission, native control guarantees and process ownership."""

import asyncio
import errno
from dataclasses import replace
import os
from pathlib import Path
import sys
import time

from pydantic import TypeAdapter
import pytest

from forgemcp.process.errors import ProcessStartError
from forgemcp.resources.admission import Admission
from forgemcp.resources.errors import LaunchDeferred, ResourceError
from forgemcp.resources.jobserver import FifoPool
from forgemcp.resources.linux import LinuxPlatform, matches_cpus, room
from forgemcp.resources.models import (
    BuildRunner,
    Deferred,
    ExecutionPlan,
    Request,
    ResourcePolicy,
    WorkSnapshot,
)
from forgemcp.resources.os_resources import (
    HostSample,
    LinuxLimits,
    LinuxPressure,
    Slots,
    Stalls,
    Usage,
    WindowsLimits,
    WindowsPressure,
)
from forgemcp.resources.policy import GIB, default_policy
from forgemcp.resources.portable import PortablePlatform
from forgemcp.resources.service import Permit, ResourceService
from forgemcp.server import argument_parser, create_runtime, operator_policy
from forgemcp.toolchain.tools import clangd, cmake, ctest


def budget(**settings) -> ResourceService:
    """Supply deterministic host headroom without a background sampling task."""
    policy = replace(default_policy("manage"), **settings)
    service = ResourceService(policy, PortablePlatform())
    service.host = HostSample(time.monotonic(), 32 * GIB, 14 * GIB, 8, 0, GIB, None)
    return service


def runner(name="ninja", version=(1, 13), **options) -> BuildRunner:
    """Describe a verified native tool without launching a version probe."""
    return BuildRunner(
        runner=name,
        version=version,
        jobserver_compatible=True,
        conflict=None,
        **options,
    )


def test_atomic_bookings_release_and_clamp():
    """Each simultaneous decision observes earlier unclaimed reservations."""
    service = budget(reserve_bytes=6 * GIB)
    with service.reserve(Request(kind="configure", key="a")):
        with service.reserve(Request(kind="build", key="b", parallel=12)) as build:
            assert isinstance(build, Permit)
            assert build.plan.initial_workers == 4
            assert service.snapshot().headroom_bytes == 0
            with service.reserve(Request(kind="ctest", key="c")) as refusal:
                assert isinstance(refusal, Deferred) and refusal.reason == "memory"
    assert service.snapshot().reserved_bytes == 0
    assert not service.snapshot().recent


def test_os_pressure_and_stale_sensor_block_starts(tmp_path):
    """Observe commit exhaustion, ancestor bounds, pressure signals and missing data."""
    service = budget()
    host = service.host
    service.host = replace(host, native=WindowsPressure(19 * GIB, 20 * GIB, None, False))
    assert service.pressure() == ("critical", 0)
    service.host = replace(host, native=WindowsPressure(None, None, 4 * GIB, False))
    assert service.pressure() == ("normal", 4 * GIB)
    for path, used in ((tmp_path, 7), (tmp_path / "child", 1)):
        path.mkdir(exist_ok=True)
        (path / "memory.max").write_text("10")
        (path / "memory.current").write_text(str(used))
    assert room((tmp_path, tmp_path / "child"), "memory.max", "memory.current") == 3
    stalls = LinuxPressure(3 * GIB, "unlimited", None, Stalls(.4, .2), None, None, 0, 0)
    service.host = replace(host, native=stalls)
    assert service.pressure() == ("critical", 0)
    service.host = replace(host, at=host.at - 10)
    with service.reserve(Request(kind="clangd", key="x")) as refusal:
        assert isinstance(refusal, Deferred) and refusal.reason == "stale"


@pytest.mark.anyio
async def test_deadline_cancellation_and_stop():
    """Keep waiters uncharged and wake every pending request on shutdown."""
    service = budget(max_total_workers=1)
    with service.reserve(Request(kind="configure", key="a")):
        with service.reserve(Request(kind="build", key="b")) as wait:
            assert wait.reason == "workers"
        deadline = asyncio.get_running_loop().time()
        with pytest.raises(ResourceError, match="timed out.*No process started"):
            await service.wait_for_change(wait.revision, deadline=deadline)
        pending = [
            asyncio.create_task(service.wait_for_change(wait.revision, deadline=deadline + 5))
            for _ in range(2)
        ]
        await asyncio.sleep(0)
        pending[0].cancel()
        with pytest.raises(asyncio.CancelledError):
            await pending[0]
        service.stop_admission()
        with pytest.raises(ResourceError, match="shutting down"):
            await pending[1]
    assert not service.bookings


@pytest.mark.anyio
async def test_dynamic_tokens_and_recovery(cpp_acceptance_project):
    """Dynamic plans omit explicit parallelism and respect pressure and caller ceilings."""
    runtime = create_runtime(cpp_acceptance_project, resource_policy=default_policy("manage"))
    service = runtime.resources
    service.capabilities = await service.platform.probe()
    service.host = budget().host
    request = Request(kind="build", key="a", parallel=3, build=runner())
    environment = {}
    try:
        with service.reserve(request) as permit:
            assert isinstance(permit, Permit)
            assert permit.plan.strategy == "jobserver"
            async with permit.launch(42, environment):
                assert "--jobserver-auth=" in environment["MAKEFLAGS"]
                assert permit.pool.slots == Slots(3, 3)
                host = service.host
                service.host = replace(host, available_bytes=0)
                await service.regulate()
                assert permit.pool.slots == Slots(1, 1)
                service.host = host
                await service.regulate()
                assert permit.pool.slots == Slots(1, 1)
                service.recover_at = 0
                await service.regulate()
                assert permit.pool.slots == Slots(2, 2)
                live = (await runtime.state_snapshot())["resources"]["active"][0]
                assert live["key"] == "a" and live["runner"] == "ninja"
                assert live["requested_parallel"] == 3
                assert [change["reason"] for change in live["slot_changes"]] == [
                    "start",
                    "critical",
                    "recovery",
                ]
        recent = (await runtime.state_snapshot())["resources"]["recent"][0]
        assert recent["slot_changes"] == live["slot_changes"]
        assert recent["elapsed_seconds"] >= live["elapsed_seconds"]
        assert not service.bookings
        assert environment["MAKEFLAGS"] not in repr(service.snapshot())
    finally:
        await service.close()


@pytest.mark.anyio
@pytest.mark.parametrize("native", [True, False])
async def test_failed_resize_remains_visible_after_recovery(
    cpp_acceptance_project,
    monkeypatch,
    native,
):
    """Retain the last safe error and keep failed targets out of the slot history."""
    runtime = create_runtime(cpp_acceptance_project, resource_policy=default_policy("manage"))
    service = runtime.resources
    service.capabilities = await service.platform.probe()
    service.host = budget().host
    request = Request(kind="build", key="test", build=runner(), parallel=3)

    async def fail(_target):
        """Simulate an endpoint error with a private filename or a policy failure."""
        if native:
            raise OSError(errno.EIO, "private message", "private endpoint")
        raise ResourceError("invalid_policy", "private policy details")

    try:
        with service.reserve(request) as permit:
            assert isinstance(permit, Permit)
            async with permit.launch(41, {}):
                service.host = replace(service.host, available_bytes=0)
                with monkeypatch.context() as patch:
                    patch.setattr(permit.pool, "resize", fail)
                    await service.regulate()
                live = (await runtime.state_snapshot())["resources"]["active"][0]
                failure = live["last_resize_failure"]
                assert failure["target"] == 1 and failure["elapsed_seconds"] >= 0
                assert failure["reason"] == ("native_failure" if native else "invalid_policy")
                assert failure["native_code"] == (errno.EIO if native else None)
                assert "private" not in repr(live)
                assert len(live["slot_changes"]) == 1 and live["slots"]["issued"] == 3
                await service.regulate()
                assert permit.pool.slots == Slots(1, 1)
        recent = (await runtime.state_snapshot())["resources"]["recent"][0]
        assert recent["last_resize_failure"] == failure and len(recent["slot_changes"]) == 2
    finally:
        await service.close()


@pytest.mark.anyio
async def test_jobserver_compatibility_and_external_owner():
    """Select fixed counts for older tools and leave inherited pools untouched."""
    service = budget()
    service.capabilities = await LinuxPlatform().probe()
    request = Request(kind="build", key="debug", build=runner("gnu_make", (4, 3)))
    with service.reserve(request) as permit:
        assert isinstance(permit, Permit)
        assert permit.plan.strategy == "fixed"
    with service.reserve(replace(request, build=runner("gnu_make", (4, 4)))) as permit:
        assert isinstance(permit, Permit)
        assert permit.plan.strategy == "jobserver"
    inherited = replace(request, build=runner(external_jobserver=True))
    with pytest.raises(ResourceError, match="MAKEFLAGS.*parallel"):
        with service.reserve(inherited):
            pytest.fail("A conflicting build must not be admitted")
    with budget(allow_external_jobserver=True).reserve(inherited) as permit:
        assert isinstance(permit, Permit)
        assert permit.plan.strategy == "unchanged"


@pytest.mark.anyio
async def test_required_control_fails_before_launch(cpp_acceptance_project):
    """Deny unverified mandatory limits without fabricating a process ID."""
    policy = default_policy("manage")
    work = tuple(
        replace(
            rule,
            linux=LinuxLimits(memory_max_bytes=4 * GIB),
            required_linux=frozenset({"memory_max"}),
        ) for rule in policy.work
    )
    service = ResourceService(replace(policy, work=work), LinuxPlatform())
    service.host = budget().host
    runtime = create_runtime(cpp_acceptance_project)
    with service.reserve(Request(kind="configure", key="a")) as permit:
        with pytest.raises(ResourceError, match="required memory_max.*delegation"):
            await runtime.processes.launch(sys.executable, ["-V"], permit=permit)
    assert not runtime.processes.records
    assert not service.bookings


@pytest.mark.anyio
@pytest.mark.parametrize("mode", ["observe", "manage"])
async def test_process_owns_permit_and_admin_snapshot(cpp_acceptance_project, mode):
    """Keep a live reservation beyond its caller scope, then release on cancellation."""
    policy = default_policy(mode)
    runtime = create_runtime(cpp_acceptance_project, resource_policy=policy)
    service = runtime.resources
    await service.initialize()
    try:
        service.host = budget().host
        with service.reserve(Request(kind="clangd", key="abc")) as permit:
            session = await runtime.processes.launch(
                sys.executable,
                ["-c", "import time; time.sleep(20)"],
                permit=permit,
            )
        async with session:
            snapshot = (await runtime.state_snapshot())["resources"]
            assert snapshot["active"][0]["process_id"] == session.process_id
            assert snapshot["active"][0]["key"] == "abc"
            assert snapshot["active"][0]["slot_changes"] == []
            assert snapshot["policy"]["reserve_bytes"] == policy.reserve_bytes
            assert snapshot["policy"]["max_total_workers"] == policy.max_total_workers
            assert snapshot["policy"]["max_clangd_sessions"] == policy.max_clangd_sessions
            assert "time.sleep" not in repr(snapshot)
            if mode == "observe":
                assert isinstance(permit, Permit)
                assert permit.plan.strategy == "unchanged"
                assert permit.group.enforcement.coverage == "sample_only"
            if mode == "manage" and sys.platform == "win32":
                assert permit.group.enforcement.coverage == "before_exec"
        assert not service.snapshot().active
        assert service.snapshot().recent[-1].usage is not None
        service.host = budget().host
        with service.reserve(Request(kind="run_test", key="missing")) as other:
            with pytest.raises(ProcessStartError, match="No process was started"):
                await runtime.processes.launch(cpp_acceptance_project / "absent", permit=other)
        assert not service.bookings
        assert len(service.snapshot().recent) == 1
    finally:
        await runtime.processes.close()
        await service.close()
    assert service.monitor is None


def test_operator_json_and_native_validation(tmp_path):
    """Round-trip a complete strict policy and exclude malformed settings from errors."""
    policy = default_policy("manage")
    config = tmp_path / "resource.json"
    config.write_bytes(TypeAdapter(ResourcePolicy).dump_json(policy))
    args = argument_parser().parse_args(["--resource-policy", os.fspath(config)])
    assert operator_policy(args) == policy
    config.write_text('{"secret_key":"sensitive"}')
    with pytest.raises(ValueError, match="--resource-policy.*ResourcePolicy") as caught:
        operator_policy(args)
    assert "sensitive" not in str(caught.value)
    for limits, reason in (
        ({"linux": LinuxLimits(memory_high_bytes=10, memory_max_bytes=5)}, "memory_high"),
        ({"windows": WindowsLimits(active_processes=0)}, "active_processes"),
    ):
        with pytest.raises(ResourceError, match=reason):
            budget(work=tuple(replace(w, **limits) for w in policy.work))


@pytest.mark.anyio
@pytest.mark.skipif(sys.platform != "linux", reason="POSIX jobserver")
async def test_fifo_reduction_waits_for_borrowed_token(tmp_path):
    """Do not refund a busy compilation until its token has actually returned."""
    fifo = FifoPool(os.fspath(tmp_path / "jobs"), 3, 3)
    try:
        assert fifo.transfer(2) == 2
        assert os.read(fifo.fd, 1) == b"+"
        assert await fifo.resize(1) == Slots(1, 2)
        assert await fifo.resize(1) == Slots(1, 2)
        os.write(fifo.fd, b"+")
        assert await fifo.resize(1) == Slots(1, 1)
    finally:
        os.close(fifo.fd)


@pytest.mark.anyio
async def test_permit_is_single_use_and_released_after_cancel():
    """Cancel a live owner and verify neither the reservation nor its child stays active."""
    service = budget()
    ready = asyncio.Event()

    async def own(permit):
        """Hold an active booking until the caller cancels this operation."""
        async with permit.launch(1, {}):
            ready.set()
            await asyncio.Event().wait()

    with service.reserve(Request(kind="run_test", key="test")) as decision:
        assert isinstance(decision, Permit)
        task = asyncio.create_task(own(decision))
        await ready.wait()
        with pytest.raises(ResourceError, match="expired.*No process started"):
            async with decision.launch(2, {}):
                pytest.fail("A claimed permit must never launch a second process")
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    assert not service.snapshot().active and not service.bookings
    assert [item.process_id for item in service.snapshot().recent] == [1]


@pytest.mark.anyio
async def test_native_cap_and_failed_placement(cpp_acceptance_project, monkeypatch):
    """Clamp worker counts to per-tree limits and report an already created process on failure."""
    policy = default_policy("manage")
    work = tuple(
        replace(
            rule,
            windows=WindowsLimits(job_commit_bytes=4 * GIB),
            linux=LinuxLimits(memory_max_bytes=4 * GIB),
        )
        for rule in policy.work
    )
    runtime = create_runtime(cpp_acceptance_project, resource_policy=replace(policy, work=work))
    service = runtime.resources
    service.host = budget().host

    async def denied(_pid):
        """Simulate failure after a child has been created and before normal handoff."""
        raise ResourceError("parent_restriction", "Private control details")

    with service.reserve(Request(kind="build", key="b")) as permit:
        assert isinstance(permit, Permit)
        assert permit.plan.initial_workers == 2
        monkeypatch.setattr(permit, "bind", denied)
        with pytest.raises(ProcessStartError, match="permissions.*process_get") as failure:
            await runtime.processes.launch(
                sys.executable,
                ["-c", "import time; time.sleep(20)"],
                permit=permit,
            )
    assert failure.value.process_id == 0
    assert "Private control details" not in str(failure.value)
    assert runtime.processes.records[0].status.current_status == "stopped"
    assert not runtime.processes.sessions and not service.bookings
    await service.close()


@pytest.mark.anyio
async def test_stale_booking_cannot_start_after_telemetry_loss():
    """Verify the last sample again between admission and the process handoff."""
    service = budget()
    with service.reserve(Request(kind="run_test", key="test")) as decision:
        assert isinstance(decision, Permit)
        service.host = None
        with pytest.raises(ResourceError, match="No process started.*fresh sample"):
            async with decision.launch(1, {}):
                pytest.fail("A stale permit must not start work")
    assert not service.bookings and not service.snapshot().recent


@pytest.mark.anyio
@pytest.mark.parametrize("kind", ["configure", "build", "ctest", "clangd"])
async def test_adapters_preserve_late_refusal_before_spawn(cpp_acceptance_project, kind):
    """Keep the typed refusal and avoid process records across real toolchain wrappers."""
    project = cpp_acceptance_project
    (project / "compile_commands.json").write_text("[]")
    processes = create_runtime(project).processes
    service = budget()
    adapter = {"clangd": clangd, "ctest": ctest}.get(kind, cmake)
    methods = adapter.create_spec(Path(sys.executable), processes).methods
    with service.reserve(Request(kind=kind, key="test")) as permit:
        service.host = None
        with pytest.raises(LaunchDeferred, match="No process started") as failure:
            if kind == "clangd":
                async with methods["connect"](project, project, permit=permit):
                    pytest.fail("A deferred clangd must not initialize")
            elif kind == "ctest":
                await methods["test"](
                    project,
                    project,
                    report_path=project / "result.xml",
                    permit=permit,
                )
            else:
                await methods[kind](project, project, permit=permit)
    assert failure.value.decision.reason == "stale"
    assert not processes.records and not service.bookings and not service.recent


@pytest.mark.anyio
async def test_admission_disarms_before_execution_and_never_replays_started_work():
    """Preserve even an unexpected transient signal once control passes to the process."""
    service = budget(wait_seconds=.04)
    request = Request(kind="run_test", key="one")
    attempts = []

    async def started(permit):
        """Outlive the admission timer and signal a failure after handoff."""
        attempts.append(permit)
        async with permit.launch(42, {}):
            await asyncio.sleep(.08)
            raise LaunchDeferred(Deferred(service.revision, "memory", GIB, 0))

    with pytest.raises(LaunchDeferred, match="fresh sample"):
        await Admission(service, request).run(started)
    assert len(attempts) == 1 and not service.bookings
    assert service.recent[0].process_id == 42


@pytest.mark.anyio
async def test_resource_timeout_during_launch_preparation():
    """Bound preparation by the same deadline without leaking reservations on cancellation."""
    service = budget(wait_seconds=.04)
    request = Request(kind="run_test", key="test")
    attempts = []

    async def prepare(permit):
        """Hold an unclaimed booking until the admission timer expires."""
        attempts.append(permit)
        await asyncio.Event().wait()

    with pytest.raises(ResourceError, match="timed out.*No process started"):
        await Admission(service, request).run(prepare)
    assert len(attempts) == 1 and not service.bookings and not service.recent


def test_only_complete_matching_peaks_raise_worker_estimates():
    """Keep operator floors and exclude partial RSS and unrelated workload samples."""
    service = ResourceService(default_policy("manage"), LinuxPlatform())
    service.host = budget().host
    usage = Usage(
        at=time.monotonic(),
        basis="cgroup_charge",
        current_bytes=0,
        peak_bytes=7 * GIB,
        cpu_seconds=None,
        read_bytes=None,
        write_bytes=None,
        processes=0,
        tasks=0,
        throttled_seconds=None,
        oom_kills=0,
        signaled_controls=frozenset(),
        partial=False,
    )
    item = WorkSnapshot(
        kind="build",
        process_id=1,
        plan=ExecutionPlan("fixed", 2, 8, None),
        slots=None,
        remaining_reservation_bytes=0,
        usage=usage,
        enforcement=None,
    )
    service.recent.extend(
        (
            replace(item, kind="ctest"),
            replace(item, usage=replace(usage, basis="job_commit")),
            replace(item, usage=replace(usage, partial=True)),
        ),
    )
    assert service.estimate("build").worker_bytes == 3 * GIB // 2
    service.recent.append(item)
    assert service.estimate("build").worker_bytes == 3 * GIB
    assert service.capacity(Request(kind="build", key="x")) == 3


def test_effective_cpuset_ranges():
    """Recognize normalized contiguous CPU ranges and reject parent restrictions."""
    requested = {1, 2, 3, 5}
    assert matches_cpus("1-3,5", requested)
    assert not matches_cpus("1-2,5", requested)
    assert not matches_cpus("1-1000000000", requested)


@pytest.mark.anyio
async def test_resource_monitor_retains_bounded_changes_and_safe_keys(cpp_acceptance_project):
    """Keep the latest changes across short builds and exclude private jobserver details."""
    runtime = create_runtime(cpp_acceptance_project, resource_policy=default_policy("manage"))
    service = runtime.resources
    service.capabilities = await service.platform.probe()
    service.host = budget().host
    request = Request(kind="build", key="debug\n" + "x" * 150, parallel=4, build=runner())
    env = {}
    try:
        with service.reserve(request) as permit:
            assert isinstance(permit, Permit)
            async with permit.launch(0, env):
                for index in range(72):
                    await permit.resize(2 if index % 2 else 1, "constrained")
                await permit.resize(2, "normal")
                live = (await runtime.state_snapshot())["resources"]["active"][0]
                assert live["key"].startswith("debugx") and len(live["key"]) <= 121
                assert len(live["slot_changes"]) == 64
                assert live["slot_changes"][-1]["issued"] == 2
                assert live["slot_changes"][-2]["target"] == 1
                assert "MAKEFLAGS" not in repr(live) and env["MAKEFLAGS"] not in repr(live)
        assert not service.snapshot().active
        assert service.snapshot().recent[0].process_id == 0
    finally:
        await service.close()


@pytest.mark.anyio
@pytest.mark.skipif(sys.platform != "linux", reason="POSIX jobserver")
async def test_monitor_distinguishes_shrink_target_from_issued_slots():
    """Publish outstanding tokens and the later refund as separate transitions."""
    service = ResourceService(default_policy("manage"), LinuxPlatform())
    service.capabilities = await service.platform.probe()
    service.host = budget().host
    request = Request(kind="build", key="release", parallel=2, build=runner())
    with service.reserve(request) as permit:
        assert isinstance(permit, Permit)
        async with permit.launch(1, {}):
            assert isinstance(permit.pool, FifoPool)
            os.read(permit.pool.fd, 1)
            await permit.resize(1, "constrained")
            os.write(permit.pool.fd, b"+")
            await permit.resize(1, "normal")
    assert [(e.target, e.issued, e.reason) for e in service.snapshot().recent[0].slot_changes] == [
        (2, 2, "start"),
        (1, 2, "pressure"),
        (1, 1, "returned"),
    ]
