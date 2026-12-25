import os
import sys

_native_dir = os.path.dirname(os.path.realpath(__file__))
if sys.platform == "win32" and hasattr(os, "add_dll_directory"):
    os.add_dll_directory(_native_dir)


def get_runtime_dir() -> str:
    return _native_dir


from .docbuilder import *  # noqa: E402, F403

__version__ = "0.1.0"
__engine_version__ = "10.0.5"
