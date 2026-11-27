"""Entry point: python3 boardview.py {site,export} ... (see kicad_boardview/cli.py). Works with python -I too."""
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kicad_boardview.cli import main  # noqa: E402

if __name__ == '__main__':
    main()
