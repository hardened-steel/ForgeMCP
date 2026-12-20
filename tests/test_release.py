"""Release metadata and source distribution validation, independent of widget behavior."""

from email.message import EmailMessage
import io
from pathlib import Path
import runpy
import stat
import tarfile
import tomllib
import zipfile

import pytest


ROOT = Path(__file__).resolve().parents[1]
verify_distributions = runpy.run_path(
    str(ROOT / "scripts" / "verify_release.py"),
)["verify_distributions"]
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]


@pytest.fixture(name="distributions")
def make_distributions(tmp_path: Path) -> Path:
    """Create small archives with real release metadata and source file names."""
    metadata = EmailMessage()
    metadata["Name"] = PROJECT["name"]
    metadata["Version"] = PROJECT["version"]
    skills = {
        path.relative_to(ROOT).as_posix(): path.read_bytes()
        for path in (ROOT / "src" / "forgemcp" / "skills").rglob("*")
        if path.is_file()
    }
    with zipfile.ZipFile(tmp_path / "package.whl", "w") as wheel:
        wheel.writestr("forge_cpp_mcp.dist-info/METADATA", metadata.as_bytes())
        wheel.writestr(
            "forgemcp/__init__.py",
            f'__version__ = "{PROJECT["version"]}"\n',
        )
        wheel.writestr("forge_cpp_mcp.dist-info/licenses/LICENSE", "MIT")
        for name, content in skills.items():
            wheel.writestr(name.removeprefix("src/"), content)
    required = {
        "hatch_build.py",
        "pyproject.toml",
        "README.md",
        "LICENSE",
        "src/forgemcp/__init__.py",
        "frontend/package.json",
        "frontend/package-lock.json",
        "frontend/vite.config.js",
    }
    required.update(
        path.relative_to(ROOT).as_posix()
        for path in (ROOT / "frontend" / "src").rglob("*")
        if path.is_file()
    )
    required.update(
        path.relative_to(ROOT).as_posix()
        for path in (ROOT / "frontend").glob("*.html")
    )
    with tarfile.open(tmp_path / "package.tar.gz", "w:gz") as source:
        for name in sorted(required | skills.keys() | {"PKG-INFO"}):
            content = metadata.as_bytes() if name == "PKG-INFO" else skills.get(name, b"source\n")
            member = tarfile.TarInfo("package/" + name)
            member.size = len(content)
            source.addfile(member, io.BytesIO(content))
    return tmp_path


def test_release_metadata_and_source_inputs_are_accepted(distributions: Path) -> None:
    assert len(verify_distributions(distributions, f'v{PROJECT["version"]}')) == 2


def test_release_rejects_wrong_tag(distributions: Path) -> None:
    with pytest.raises(ValueError, match="Expected tag"):
        verify_distributions(distributions, "v99.0.0")


def test_release_rejects_stale_packages(distributions: Path) -> None:
    (distributions / "old.whl").write_bytes(b"stale")
    with pytest.raises(ValueError, match="exactly one wheel"):
        verify_distributions(distributions)


@pytest.mark.parametrize(
    ("name", "replacement", "error"),
    [
        ("forgemcp/__init__.py", b'__version__ = "99.0.0"\n', "Runtime version"),
        ("forgemcp/skills/forgemcp-debug-hang/SKILL.md", b"outdated", "differs from source"),
        ("forgemcp/skills/forgemcp-debug-hang/agents/openai.yaml", None, "openai.yaml"),
    ],
)
def test_release_rejects_invalid_wheel(
    distributions: Path,
    name: str,
    replacement: bytes | None,
    error: str,
) -> None:
    """Reject version drift and missing or stale skill files in wheels."""
    with zipfile.ZipFile(distributions / "package.whl") as wheel:
        files = {path: wheel.read(path) for path in wheel.namelist()}
    if replacement is None:
        del files[name]
    else:
        files[name] = replacement
    with zipfile.ZipFile(distributions / "package.whl", "w") as wheel:
        for path, content in files.items():
            wheel.writestr(path, content)
    with pytest.raises(ValueError, match=error):
        verify_distributions(distributions)


def test_release_rejects_duplicate_wheel_skill(distributions: Path) -> None:
    """Reject duplicate paths even when both copies match the source."""
    name = "forgemcp/skills/forgemcp-debug-hang/SKILL.md"
    with zipfile.ZipFile(distributions / "package.whl", "a") as wheel:
        with pytest.warns(UserWarning, match="Duplicate name"):
            wheel.writestr(name, wheel.read(name))
    with pytest.raises(ValueError, match="Duplicate skill entry.*forgemcp-debug-hang/SKILL"):
        verify_distributions(distributions)


def test_release_rejects_wheel_skill_symlink(distributions: Path) -> None:
    """Check Unix file types in wheel entries even on Windows."""
    link = zipfile.ZipInfo("forgemcp/skills/forgemcp-debug-hang/alias")
    link.create_system = 3
    link.external_attr = (stat.S_IFLNK | 0o777) << 16
    with zipfile.ZipFile(distributions / "package.whl", "a") as wheel:
        wheel.writestr(link, "SKILL.md")
    with pytest.raises(ValueError, match="Unsupported skill entry.*forgemcp-debug-hang/alias"):
        verify_distributions(distributions)


@pytest.mark.parametrize(
    ("kind", "name", "error"),
    [
        (tarfile.REGTYPE, "SKILL.md", "Duplicate skill entry"),
        (tarfile.SYMTYPE, "alias", "Unsupported skill entry"),
        (tarfile.LNKTYPE, "alias", "Unsupported skill entry"),
    ],
)
def test_release_rejects_shadowed_or_linked_source_skills(
    distributions: Path,
    kind: bytes,
    name: str,
    error: str,
) -> None:
    """Prepend a stale file or an extra link before the valid source entries."""
    path = distributions / "package.tar.gz"
    original = io.BytesIO(path.read_bytes())
    prefix = "package/src/forgemcp/skills/forgemcp-debug-hang/"
    entry = tarfile.TarInfo(prefix + name)
    entry.type = kind
    with tarfile.open(path, "w:gz") as source:
        if entry.isfile():
            entry.size = len(b"stale")
            source.addfile(entry, io.BytesIO(b"stale"))
        else:
            entry.linkname = "SKILL.md" if entry.issym() else prefix + "SKILL.md"
            source.addfile(entry)
        with tarfile.open(fileobj=original) as clean:
            for member in clean:
                with clean.extractfile(member) as content:
                    source.addfile(member, content)
    with pytest.raises(ValueError, match=f"{error}.*{prefix}{name}"):
        verify_distributions(distributions)


@pytest.mark.parametrize(
    "missing",
    [
        "frontend/package-lock.json",
        "src/forgemcp/skills/forgemcp-explore-cpp/SKILL.md",
    ],
)
def test_release_rejects_missing_source_file(distributions: Path, missing: str) -> None:
    """Require the frontend lockfile and bundled skills when rebuilding from source."""
    with tarfile.open(distributions / "package.tar.gz") as source:
        files = {}
        for member in source.getmembers():
            extracted = source.extractfile(member)
            assert extracted is not None
            with extracted:
                files[member.name] = extracted.read()
    del files["package/" + missing]
    with tarfile.open(distributions / "package.tar.gz", "w:gz") as source:
        for name, content in files.items():
            member = tarfile.TarInfo(name)
            member.size = len(content)
            source.addfile(member, io.BytesIO(content))
    with pytest.raises(ValueError, match=missing):
        verify_distributions(distributions)
