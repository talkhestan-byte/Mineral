# -*- coding: utf-8 -*-
"""Verify the print-layout settings are stored in one shared user-data location."""
import json
import os
import tempfile
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from modules import print_layout_editor as editor


def main():
    with tempfile.TemporaryDirectory(prefix="mineral-layout-") as root:
        os.environ["LOCALAPPDATA"] = root
        expected = {
            "technical-line:0": {"x": 17.5, "y": -3},
            "__size__:row:0:1": {"height": 21.0},
        }
        editor._write_layout_file(expected)
        path = Path(editor._layout_file_path())
        assert path.exists(), "Shared layout file was not created"
        assert json.loads(path.read_text(encoding="utf-8")) == expected
        assert editor._layout_json() == expected, "Saved shared layout was not read back"
        assert path.parent.name == "MineralZarin", "Unexpected shared settings folder"
    print("SHARED_PRINT_LAYOUT_PERSISTENCE_OK")


if __name__ == "__main__":
    main()
