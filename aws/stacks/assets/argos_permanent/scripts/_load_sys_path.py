import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))


def noop():
    """This is just to stop Intellij form optimizing imports and removing _load_sys_path"""
    pass
