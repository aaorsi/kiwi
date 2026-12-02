"""Build an installable Codex marketplace snapshot in dist/."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / ".codex-plugin/plugin.json"


def main():
    version = json.loads(MANIFEST.read_text(encoding="utf-8"))["version"]
    name = f"kiwi-codex-{version}"
    output = ROOT / "dist" / f"{name}.zip"
    output.parent.mkdir(exist_ok=True)
    sources = [
        MANIFEST,
        ROOT / ".agents/plugins/marketplace.json",
        ROOT / "run_kiwi.py",
        ROOT / "README.md",
        *sorted((ROOT / ".agents/skills").rglob("*.md")),
        *sorted((ROOT / "kiwi").glob("*.py")),
    ]

    with TemporaryDirectory(dir=output.parent) as temporary:
        archive = Path(temporary) / output.name
        with ZipFile(archive, "w", compression=ZIP_DEFLATED) as package:
            for source in sources:
                package.write(source, Path(name) / source.relative_to(ROOT))
        archive.replace(output)

    print(output)


if __name__ == "__main__":
    main()
