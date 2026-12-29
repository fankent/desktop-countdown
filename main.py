"""Entry point for both ``python main.py`` and the packaged executable."""

import sys

from countdown_bar.app import main

if __name__ == "__main__":
    sys.exit(main())
