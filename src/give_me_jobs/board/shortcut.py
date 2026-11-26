"""The Windows desktop shortcut setup creates: "give-me-jobs" opens the Job board without a terminal.

It starts `gmj ui` (the same entry point, so a board already running is reused) with the windowless Python beside
the one that ran setup, in the project folder, so no console window is left for the Candidate to manage.
`GMJ_DESKTOP` puts it in another folder than the Desktop."""
from __future__ import annotations

import ctypes
import os
import sys
from pathlib import Path

NAME = "give-me-jobs"
ARGUMENTS = "-m give_me_jobs.cli ui"
DESCRIPTION = "Open the give-me-jobs Job board"
_FOLDERID_DESKTOP = "{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}"


def create(root: Path, folder: Path) -> Path:
    """Write the shortcut into `folder`, starting the board of the project at `root`; return the shortcut's path.
    One already there is replaced, so running setup again never makes a second one."""
    path = Path(folder) / f"{NAME}.lnk"
    _write_link(path, target=Path(sys.executable).with_name("pythonw.exe"), arguments=ARGUMENTS,
                folder=Path(root).resolve(), description=DESCRIPTION)
    return path


def desktop() -> Path:
    """Where the shortcut goes: `GMJ_DESKTOP` when set, else the Desktop Windows shows (wherever OneDrive put it)."""
    if os.environ.get("GMJ_DESKTOP"):
        return Path(os.environ["GMJ_DESKTOP"])
    found = ctypes.c_wchar_p()
    ctypes.oledll.shell32.SHGetKnownFolderPath(ctypes.byref(_GUID(_FOLDERID_DESKTOP)), 0, None, ctypes.byref(found))
    try:
        return Path(found.value)
    finally:
        ctypes.windll.ole32.CoTaskMemFree(found)


def windowless() -> bool:
    """Whether this is the windowless Python the shortcut starts: nothing it prints is ever seen."""
    return Path(sys.executable).name.lower() == "pythonw.exe"


def message_box(text: str) -> None:
    """Tell the Candidate something in a Windows message box: the only way a windowless board can."""
    ctypes.windll.user32.MessageBoxW(None, text, NAME, 0x10)  # MB_OK | MB_ICONERROR


def main(argv: list[str] | None = None) -> None:
    """`python -m give_me_jobs.board.shortcut [project root]`: the setup step, run by setup.ps1."""
    from ..config import find_root
    args = sys.argv[1:] if argv is None else argv
    root = Path(args[0]).resolve() if args else find_root()
    if os.name != "nt":
        print("  no desktop shortcut on this system: open the board with `uv run gmj ui`")
        return
    try:
        path = create(root, desktop())
    except OSError as e:
        sys.exit(f"desktop shortcut not created: {e}")
    print(f"  {path} opens the Job board of this folder (re-running setup replaces it)")


# ------------------------------------------------------------ Windows' shell link (IShellLinkW), through ctypes
# The COM interface keeps every path in Unicode; the scripting one (WScript.Shell) would turn a folder name with a
# character outside the system's code page (say "→") into "?" and break the shortcut.
class _GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort), ("Data3", ctypes.c_ushort),
                ("Data4", ctypes.c_ubyte * 8)]

    def __init__(self, text: str):
        super().__init__()
        ctypes.oledll.ole32.CLSIDFromString(text, ctypes.byref(self))


_CLSID_SHELL_LINK = "{00021401-0000-0000-C000-000000000046}"
_IID_SHELL_LINK_W = "{000214F9-0000-0000-C000-000000000046}"
_IID_PERSIST_FILE = "{0000010B-0000-0000-C000-000000000046}"
# positions in the interfaces' method tables
_QUERY_INTERFACE, _RELEASE = 0, 2
_SET_DESCRIPTION, _SET_WORKING_DIRECTORY, _SET_ARGUMENTS, _SET_PATH = 7, 9, 11, 20  # IShellLinkW
_SAVE = 6  # IPersistFile


def _call(obj: ctypes.c_void_p, index: int, *args, restype=None):
    """Call method `index` of the COM object `obj` (by default it returns an HRESULT, and a failure raises
    OSError). HRESULT exists on Windows only, so it is looked up here: the module imports on every system."""
    table = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    types = [ctypes.c_wchar_p if isinstance(a, str) else type(a) for a in args]
    method = ctypes.WINFUNCTYPE(restype or ctypes.HRESULT, ctypes.c_void_p, *types)(table[index])
    return method(obj, *args)


def _write_link(path: Path, *, target: Path, arguments: str, folder: Path, description: str) -> None:
    ole32 = ctypes.oledll.ole32
    ole32.CoInitialize(None)  # S_FALSE when this thread already had COM: still to be balanced below
    link, file = ctypes.c_void_p(), ctypes.c_void_p()
    try:
        ole32.CoCreateInstance(ctypes.byref(_GUID(_CLSID_SHELL_LINK)), None, 1,  # CLSCTX_INPROC_SERVER
                               ctypes.byref(_GUID(_IID_SHELL_LINK_W)), ctypes.byref(link))
        _call(link, _SET_PATH, str(target))
        _call(link, _SET_ARGUMENTS, arguments)
        _call(link, _SET_WORKING_DIRECTORY, str(folder))
        _call(link, _SET_DESCRIPTION, description)
        _call(link, _QUERY_INTERFACE, ctypes.pointer(_GUID(_IID_PERSIST_FILE)), ctypes.pointer(file))
        _call(file, _SAVE, str(path), ctypes.c_int(1))  # and remember it as the shortcut's file
    finally:
        for obj in (file, link):
            if obj:
                _call(obj, _RELEASE, restype=ctypes.c_ulong)
        ole32.CoUninitialize()


if __name__ == "__main__":
    main()
