"""Streamlit Community Cloud entrypoint for Wild Rift Damage Lab."""

from pathlib import Path
import sys

_HERE = Path(__file__).resolve().parent
for _p in (_HERE.parents[1] / "src", _HERE):  # repo src/ and this legacy folder (wr_streamlit)
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from wr_streamlit.app import main  # noqa: E402

if __name__ == "__main__":
    main()
