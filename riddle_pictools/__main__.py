"""`python -m riddle_pictools` opens the app.

With a command (process, rename, formats, --help) it runs the command line tool.
With only file or folder paths (e.g. "Open with" or dropping files on the exe)
it opens the app with those images loaded.
"""

import sys

COMMANDS = {"process", "rename", "formats", "-h", "--help", "--version"}


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] in COMMANDS:
        from .cli import main as cli_main

        return cli_main()
    from .gui.app import run

    return run()


if __name__ == "__main__":
    sys.exit(main())
