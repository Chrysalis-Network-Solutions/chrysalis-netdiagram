from pathlib import Path
import sys


def _prepare_import_path() -> None:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        bundle_dir = Path(sys._MEIPASS)
        if str(bundle_dir) not in sys.path:
            sys.path.insert(0, str(bundle_dir))
    else:
        src_dir = Path(__file__).resolve().parents[1]
        if str(src_dir) not in sys.path:
            sys.path.insert(0, str(src_dir))


_prepare_import_path()

from netdiagram.cli import main  # noqa: E402


if __name__ == "__main__":
    main()