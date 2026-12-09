"""The user PATH of Windows: one folder added, the rest left exactly as it was, and the change announced so that the
terminals opened afterwards see it. Read and written in the registry (HKCU\\Environment), with no PowerShell: an
entry such as %JAVA_HOME%\\bin stays a variable, an empty or absent PATH is a PATH of one folder."""
import ntpath   # Windows rules on every system: \\ and / alike, case ignored, %VAR% expanded

KEY = "Environment"
HWND_BROADCAST, WM_SETTINGCHANGE, SMTO_ABORTIFHUNG = 0xFFFF, 0x001A, 0x0002


def _same(entry: str, folder: str) -> bool:
    norm = lambda p: ntpath.normcase(ntpath.normpath(ntpath.expandvars(p.strip().strip('"')))).rstrip("\\")
    return bool(entry.strip()) and norm(entry) == norm(folder)


def with_folder(value: str, folder: str):
    """The PATH value with folder appended, or None when it is already there; empty entries are dropped."""
    entries = [e for e in (value or "").split(";") if e.strip()]
    if any(_same(e, folder) for e in entries):
        return None
    return ";".join(entries + [folder])


def add(folder: str) -> bool:
    """Append folder to the user PATH; True when written, False when it was there already. OSError when the registry refuses."""
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_READ | winreg.KEY_WRITE) as key:
        try:
            value, kind = winreg.QueryValueEx(key, "Path")
        except FileNotFoundError:
            value, kind = "", winreg.REG_EXPAND_SZ
        new = with_folder(value, folder)
        if new is None:
            return False
        winreg.SetValueEx(key, "Path", 0, kind if kind == winreg.REG_SZ else winreg.REG_EXPAND_SZ, new)
    return True


def announce() -> bool:
    """Tell Windows the environment changed, as the Environment Variables dialog does; False when the message could not be sent."""
    try:
        import ctypes
        from ctypes import wintypes
        send = ctypes.WinDLL("user32").SendMessageTimeoutW
        send.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPCWSTR, wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t))
        result = ctypes.c_size_t()
        return bool(send(HWND_BROADCAST, WM_SETTINGCHANGE, 0, KEY, SMTO_ABORTIFHUNG, 5000, ctypes.byref(result)))
    except (OSError, AttributeError, ImportError):
        return False
