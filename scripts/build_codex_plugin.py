"""Build an installable Codex marketplace snapshot in dist/."""

from build_skill_packages import build


if __name__ == "__main__":
    print(build("codex"))
