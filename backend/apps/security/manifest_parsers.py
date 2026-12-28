"""Static dependency manifest parsers (never executes pip, npm, or setup scripts)."""
from dataclasses import dataclass
import json
import re

_REQ_LINE_RE = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)(?:\[[^\]]+\])?\s*==\s*([A-Za-z0-9.+!_-]+)")


@dataclass(frozen=True)
class DependencyCoordinate:
    ecosystem: str  # PyPI | npm
    name: str
    version: str
    manifest_path: str


def parse_requirements_txt(content: str, manifest_path: str = "requirements.txt") -> list[DependencyCoordinate]:
    deps: list[DependencyCoordinate] = []
    seen: set[tuple[str, str]] = set()
    for raw_line in (content or "").splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line or line.startswith(("-", "git+", "http://", "https://")):
            continue
        match = _REQ_LINE_RE.match(line)
        if not match:
            continue
        name = match.group(1).strip()
        version = match.group(2).strip()
        key = (name.lower(), version)
        if key not in seen:
            seen.add(key)
            deps.append(DependencyCoordinate(ecosystem="PyPI", name=name, version=version, manifest_path=manifest_path))
    return deps


def parse_package_lock_json(content: str, manifest_path: str = "package-lock.json") -> list[DependencyCoordinate]:
    try:
        data = json.loads(content or "{}")
    except ValueError:
        return []
    deps: list[DependencyCoordinate] = []
    seen: set[tuple[str, str]] = set()

    # npm lockfile v2/v3
    packages = data.get("packages")
    if isinstance(packages, dict):
        for pkg_path, info in packages.items():
            if not pkg_path or not isinstance(info, dict):
                continue
            version = str(info.get("version") or "").strip()
            if not version:
                continue
            name = pkg_path.split("node_modules/")[-1].strip()
            if name and (name, version) not in seen:
                seen.add((name, version))
                deps.append(DependencyCoordinate(ecosystem="npm", name=name, version=version, manifest_path=manifest_path))
        return deps

    # npm lockfile v1
    legacy_deps = data.get("dependencies")
    if isinstance(legacy_deps, dict):
        for name, info in legacy_deps.items():
            if isinstance(info, dict) and info.get("version"):
                ver = str(info["version"]).strip()
                if (name, ver) not in seen:
                    seen.add((name, ver))
                    deps.append(DependencyCoordinate(ecosystem="npm", name=name, version=ver, manifest_path=manifest_path))
    return deps


def parse_package_json(content: str, manifest_path: str = "package.json") -> list[DependencyCoordinate]:
    try:
        data = json.loads(content or "{}")
    except ValueError:
        return []
    deps: list[DependencyCoordinate] = []
    seen: set[tuple[str, str]] = set()
    for section in ("dependencies", "devDependencies"):
        mapping = data.get(section)
        if not isinstance(mapping, dict):
            continue
        for name, raw_ver in mapping.items():
            cleaned = str(raw_ver or "").strip().lstrip("^~=")
            if not cleaned or any(ch in cleaned for ch in ("*", " ", ">", "<", "|", "file:", "git+")):
                continue
            if (name, cleaned) not in seen:
                seen.add((name, cleaned))
                deps.append(DependencyCoordinate(ecosystem="npm", name=name, version=cleaned, manifest_path=manifest_path))
    return deps


def extract_dependencies_from_files(file_map: dict[str, str]) -> list[DependencyCoordinate]:
    coords: list[DependencyCoordinate] = []
    for path, content in file_map.items():
        lower = path.lower()
        name = lower.rsplit("/", 1)[-1]
        if name.startswith("requirements") and name.endswith(".txt"):
            coords.extend(parse_requirements_txt(content, manifest_path=path))
        elif name == "package-lock.json":
            coords.extend(parse_package_lock_json(content, manifest_path=path))
        elif name == "package.json":
            coords.extend(parse_package_json(content, manifest_path=path))
    return coords
