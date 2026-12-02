"""Launch Kiwi from its Codex plugin or source checkout."""

import sys


def main():
    if sys.version_info < (3, 11):
        print("Kiwi requires Python 3.11 or newer. Use that Python to run this file.", file=sys.stderr)
        return 2

    sys.dont_write_bytecode = True
    from kiwi.cli import main as run_cli

    return run_cli()


if __name__ == "__main__":
    raise SystemExit(main())
