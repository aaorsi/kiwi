"""Build Kiwi's Codex marketplace, Claude plugin, and portable Agent Skill ZIPs."""

import argparse
import json
import posixpath
import re
import tomllib
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
SKILLS = PurePosixPath(".agents/skills")
CODEX_MANIFEST = PurePosixPath(".codex-plugin/plugin.json")
CLAUDE_MANIFEST = PurePosixPath(".claude-plugin/plugin.json")
README_FILES = (
    PurePosixPath("README.md"),
    PurePosixPath("docs/images/kiwi-pixel.png"),
    PurePosixPath("docs/images/kiwi-workflow.png"),
)
TARGETS = ("codex", "claude", "skill")
LINK = re.compile(r"\]\(([^\s():#]+)(#[^\s()]*)?\)")


def package_paths(target, version):
    """Map repository files to their paths inside the selected archive."""
    engine = [PurePosixPath("run_kiwi.py"), *sorted(
        PurePosixPath(path.relative_to(ROOT)) for path in (ROOT / "kiwi").glob("*.py")
    )]
    skills = sorted(
        PurePosixPath(path.relative_to(ROOT)) for path in (ROOT / SKILLS).rglob("*.md")
    )
    if target == "codex":
        prefix = PurePosixPath(f"kiwi-codex-{version}")
        files = [
            CODEX_MANIFEST, PurePosixPath(".agents/plugins/marketplace.json"),
            *README_FILES, *engine, *skills,
        ]
        return {path: prefix / path for path in files}
    if target == "claude":
        return {
            **{path: path for path in [CLAUDE_MANIFEST, *README_FILES, *engine]},
            **{path: PurePosixPath("skills") / path.relative_to(SKILLS) for path in skills},
        }

    skill_root = PurePosixPath("kiwi")
    orchestrator = SKILLS / "kiwi"
    paths = {path: skill_root / "scripts" / path for path in engine}
    for path in skills:
        if path.is_relative_to(orchestrator):
            paths[path] = skill_root / path.relative_to(orchestrator)
        elif path.name == "SKILL.md" and path.parent.parent == SKILLS:
            paths[path] = skill_root / "references" / f"{path.parent.name}.md"
        else:
            paths[path] = skill_root / "references" / path.relative_to(SKILLS)
    return paths


def relocate_links(source, contents, paths):
    """Keep local Markdown links pointing at their bundled files."""
    def replace(match):
        link, fragment = match.groups()
        resolved = PurePosixPath(posixpath.normpath(source.parent / link))
        if resolved not in paths:
            return match.group()
        destination = posixpath.relpath(paths[resolved], paths[source].parent)
        return f"]({destination}{fragment or ''})"

    return LINK.sub(replace, contents)


def build(target, output_dir=None):
    if target not in TARGETS:
        raise ValueError(f"Unknown package target: {target}")
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    version = project["project"]["version"]
    if target != "skill":
        manifest = CODEX_MANIFEST if target == "codex" else CLAUDE_MANIFEST
        metadata = json.loads((ROOT / manifest).read_text(encoding="utf-8"))
        if metadata["version"] != version:
            raise ValueError(f"{manifest} version must match pyproject.toml")
    paths = package_paths(target, version)
    output = (output_dir or ROOT / "dist") / f"kiwi-{target}-{version}.zip"
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temporary:
        archive = Path(temporary) / output.name
        with ZipFile(archive, "w", compression=ZIP_DEFLATED) as package:
            for source, destination in paths.items():
                if target == "claude" and source == CLAUDE_MANIFEST:
                    # The upload ZIP uses Claude's default skills/ layout.
                    del metadata["skills"]
                    package.writestr(str(destination), json.dumps(metadata, indent=2) + "\n")
                elif target != "codex" and source.suffix == ".md":
                    contents = (ROOT / source).read_text(encoding="utf-8")
                    package.writestr(str(destination), relocate_links(source, contents, paths))
                else:
                    package.write(ROOT / source, destination)
        archive.replace(output)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", nargs="?", choices=(*TARGETS, "all"), default="all")
    target = parser.parse_args().target
    for item in TARGETS if target == "all" else (target,):
        print(build(item))


if __name__ == "__main__":
    main()
