"""Verify distribution metadata, packaged assets, and frontend build sources."""

from __future__ import annotations

import argparse
import ast
from email.parser import BytesParser
import hashlib
from pathlib import Path
import stat
import tarfile
import tomllib
import zipfile


def skill_file_names(
    archive: zipfile.ZipFile | tarfile.TarFile,
    prefix: str,
) -> set[str]:
    """Reject duplicate paths, links and special files before reading skills by name."""
    entries = archive.infolist() if isinstance(archive, zipfile.ZipFile) else archive.getmembers()
    seen = set()
    files = set()
    for entry in entries:
        name = entry.filename if isinstance(entry, zipfile.ZipInfo) else entry.name
        if not name.startswith(prefix) and name != prefix.rstrip("/"):
            continue
        path = name.rstrip("/")
        if path in seen:
            raise ValueError(f"Duplicate skill entry: {name}.")
        seen.add(path)
        if isinstance(entry, zipfile.ZipInfo):
            directory = entry.is_dir()
            # ZIP writers can omit Unix file type bits.
            kind = stat.S_IFMT(entry.external_attr >> 16)
            valid = kind in (0, stat.S_IFDIR if directory else stat.S_IFREG)
        else:
            directory = entry.isdir()
            valid = directory or entry.isfile()
        if not valid:
            raise ValueError(f"Unsupported skill entry: {name}.")
        if not directory:
            files.add(name)
    return files


def verify_skill_files(
    skills: Path,
    archive: zipfile.ZipFile | tarfile.TarFile,
    prefix: str,
) -> None:
    """Check that the archive contains exactly the bundled skill files and bytes."""
    expected = {
        prefix + path.relative_to(skills).as_posix(): path
        for path in skills.rglob("*")
        if path.is_file()
    }
    if not any(name.endswith("/SKILL.md") for name in expected):
        raise ValueError("The source tree has no bundled skills.")
    actual = skill_file_names(archive, prefix)
    if differences := expected.keys() ^ actual:
        raise ValueError(f"Missing or unexpected skill files: {sorted(differences)}.")
    for name, path in expected.items():
        if isinstance(archive, zipfile.ZipFile):
            member = archive.open(name)
        else:
            member = archive.extractfile(name)
        if member is None:
            raise ValueError(f"Unreadable skill file: {name}.")
        with member:
            if member.read() != path.read_bytes():
                raise ValueError(f"Packaged skill file differs from source: {name}.")


def verify_distributions(directory: Path, tag: str | None = None) -> list[Path]:
    """Reject incomplete distributions or mismatched package, source, and tag versions."""
    root = Path(__file__).resolve().parents[1]
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    version = project["version"]
    if tag is not None and tag != f"v{version}":
        raise ValueError(f"Expected tag v{version}, got {tag!r}.")

    wheels = list(directory.glob("*.whl"))
    sources = list(directory.glob("*.tar.gz"))
    if len(wheels) != 1 or len(sources) != 1:
        raise ValueError("Expected exactly one wheel and one source distribution.")

    skills = root / "src" / "forgemcp" / "skills"
    with zipfile.ZipFile(wheels[0]) as wheel:
        names = set(wheel.namelist())
        metadata_paths = [
            name
            for name in names
            if name.endswith(".dist-info/METADATA")
        ]
        if len(metadata_paths) != 1:
            raise ValueError("Expected one wheel metadata file.")
        metadata = BytesParser().parsebytes(wheel.read(metadata_paths[0]))
        if metadata["Name"] != project["name"] or metadata["Version"] != version:
            raise ValueError("Wheel metadata does not match pyproject.toml.")
        module = ast.parse(wheel.read("forgemcp/__init__.py"))
        versions = [
            node.value.value
            for node in module.body
            if isinstance(node, ast.Assign)
            and any(
                isinstance(target, ast.Name) and target.id == "__version__"
                for target in node.targets
            )
            and isinstance(node.value, ast.Constant)
        ]
        if versions != [version]:
            raise ValueError("Runtime version does not match package metadata.")
        for name in sorted(names):
            if not name.startswith("forgemcp/") or not name.endswith(".py"):
                continue
            for node in ast.walk(ast.parse(wheel.read(name))):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id in {"Widget", "IconFile"}
                    and node.args
                    and isinstance(node.args[0], ast.Constant)
                    and isinstance(node.args[0].value, str)
                ):
                    asset = "forgemcp/" + node.args[0].value
                    if asset not in names or not wheel.read(asset):
                        raise ValueError(f"Missing or empty packaged asset: {asset}.")
        if not any(name.endswith("/licenses/LICENSE") for name in names):
            raise ValueError("Wheel is missing its license file.")
        verify_skill_files(skills, wheel, "forgemcp/skills/")

    with tarfile.open(sources[0]) as source:
        members = source.getnames()
        prefixes = {name.split("/", 1)[0] for name in members}
        if len(prefixes) != 1:
            raise ValueError("Source distribution must have one root directory.")
        prefix = prefixes.pop() + "/"
        names = {name.removeprefix(prefix) for name in members}
        required = {
            "hatch_build.py",
            "pyproject.toml",
            "README.md",
            "LICENSE",
            "PKG-INFO",
            "src/forgemcp/__init__.py",
            "frontend/package.json",
            "frontend/package-lock.json",
            "frontend/vite.config.js",
        }
        required.update(
            path.relative_to(root).as_posix()
            for path in (root / "frontend" / "src").rglob("*")
            if path.is_file()
        )
        required.update(
            path.relative_to(root).as_posix()
            for path in (root / "frontend").glob("*.html")
        )
        if missing := required - names:
            raise ValueError(f"Source distribution is missing: {sorted(missing)}.")
        verify_skill_files(skills, source, prefix + "src/forgemcp/skills/")
        if any(
            "node_modules" in name.split("/") or "__pycache__" in name.split("/")
            for name in names
        ):
            raise ValueError("Source distribution includes local dependencies or caches.")
        info = source.extractfile(prefix + "PKG-INFO")
        if info is None:
            raise ValueError("Source metadata is missing.")
        with info:
            metadata = BytesParser().parsebytes(info.read())
        if metadata["Name"] != project["name"] or metadata["Version"] != version:
            raise ValueError("Source metadata does not match pyproject.toml.")
    return [wheels[0], sources[0]]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--tag")
    parser.add_argument("--checksums", action="store_true")
    arguments = parser.parse_args()
    packages = verify_distributions(arguments.directory, arguments.tag)
    if arguments.checksums:
        lines = [
            f"{hashlib.sha256(package.read_bytes()).hexdigest()}  {package.name}\n"
            for package in sorted(packages)
        ]
        (arguments.directory / "SHA256SUMS").write_text(
            "".join(lines),
            encoding="utf-8",
        )
    print("Verified package versions, assets, skills, license, and source build inputs.")


if __name__ == "__main__":
    main()
