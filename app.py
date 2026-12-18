"""Root Streamlit entrypoint for Wild Rift Build Lab (`uv run streamlit run app.py`)."""

from pathlib import Path
import sys

_SRC_DIR = Path(__file__).resolve().parent / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from wr_damage_lab.ui.app import main  # noqa: E402

if __name__ == "__main__":
    main()
