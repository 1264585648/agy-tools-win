"""Raw Win32 bindings (ctypes) used by the osapi package. Import only on Windows.

[INPUT] 无项目内依赖
[OUTPUT]
- cred_read / cred_write / cred_delete: 凭据管理器通用凭据读写
- lock_file / unlock_file: LockFileEx 字节锁
- process_snapshot / process_alive / terminate_process / process_command_line /
  process_start_time: 进程枚举与查询
- short_path: 8.3 短路径
- file_version: 读取 PE 可执行文件的版本号
- reset_console: 复位控制台输入输出模式
[POS] Win32 绑定。osapi 包内唯一直接调用 Win32 API 的地方，函数签名全部显式声明以适配 64 位句柄。
"""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes
from typing import NamedTuple

if sys.platform != "win32":  # pragma: no cover - guarded by callers
    raise ImportError("agylib.osapi._win32 is Windows-only")

_advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_ntdll = ctypes.WinDLL("ntdll")
_version = ctypes.WinDLL("version", use_last_error=True)

ERROR_NOT_FOUND = 1168
_CRED_TYPE_GENERIC = 1
_CRED_PERSIST_LOCAL_MACHINE = 2
_LOCKFILE_FAIL_IMMEDIATELY = 0x1
_LOCKFILE_EXCLUSIVE_LOCK = 0x2
_TH32CS_SNAPPROCESS = 0x2
_PROCESS_TERMINATE = 0x0001
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_STILL_ACTIVE = 259
_INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
_PROCESS_COMMAND_LINE_INFORMATION = 60


class _CREDENTIAL(ctypes.Structure):
    _fields_ = [
        ("Flags", wintypes.DWORD),
        ("Type", wintypes.DWORD),
        ("TargetName", wintypes.LPWSTR),
        ("Comment", wintypes.LPWSTR),
        ("LastWritten", wintypes.FILETIME),
        ("CredentialBlobSize", wintypes.DWORD),
        ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
        ("Persist", wintypes.DWORD),
        ("AttributeCount", wintypes.DWORD),
        ("Attributes", ctypes.c_void_p),
        ("TargetAlias", wintypes.LPWSTR),
        ("UserName", wintypes.LPWSTR),
    ]


class _OVERLAPPED(ctypes.Structure):
    _fields_ = [
        ("Internal", ctypes.c_size_t),
        ("InternalHigh", ctypes.c_size_t),
        ("Offset", wintypes.DWORD),
        ("OffsetHigh", wintypes.DWORD),
        ("hEvent", wintypes.HANDLE),
    ]


class _PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", wintypes.LONG),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


class _UnicodeString(ctypes.Structure):  # UNICODE_STRING
    _fields_ = [
        ("Length", wintypes.USHORT),
        ("MaximumLength", wintypes.USHORT),
        ("Buffer", wintypes.LPWSTR),
    ]


def _bind(dll: ctypes.WinDLL, name: str, restype: object, *argtypes: object) -> ctypes._CFuncPtr:
    func = getattr(dll, name)
    func.argtypes = list(argtypes)
    func.restype = restype
    return func


_PCRED = ctypes.POINTER(_CREDENTIAL)
_CredReadW = _bind(
    _advapi32,
    "CredReadW",
    wintypes.BOOL,
    wintypes.LPCWSTR,
    wintypes.DWORD,
    wintypes.DWORD,
    ctypes.POINTER(_PCRED),
)
_CredWriteW = _bind(_advapi32, "CredWriteW", wintypes.BOOL, _PCRED, wintypes.DWORD)
_CredDeleteW = _bind(
    _advapi32, "CredDeleteW", wintypes.BOOL, wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD
)
_CredFree = _bind(_advapi32, "CredFree", None, ctypes.c_void_p)

_LockFileEx = _bind(
    _kernel32,
    "LockFileEx",
    wintypes.BOOL,
    wintypes.HANDLE,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    ctypes.POINTER(_OVERLAPPED),
)
_UnlockFileEx = _bind(
    _kernel32,
    "UnlockFileEx",
    wintypes.BOOL,
    wintypes.HANDLE,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    ctypes.POINTER(_OVERLAPPED),
)
_CreateToolhelp32Snapshot = _bind(
    _kernel32, "CreateToolhelp32Snapshot", wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD
)
_Process32FirstW = _bind(
    _kernel32,
    "Process32FirstW",
    wintypes.BOOL,
    wintypes.HANDLE,
    ctypes.POINTER(_PROCESSENTRY32W),
)
_Process32NextW = _bind(
    _kernel32,
    "Process32NextW",
    wintypes.BOOL,
    wintypes.HANDLE,
    ctypes.POINTER(_PROCESSENTRY32W),
)
_OpenProcess = _bind(
    _kernel32, "OpenProcess", wintypes.HANDLE, wintypes.DWORD, wintypes.BOOL, wintypes.DWORD
)
_CloseHandle = _bind(_kernel32, "CloseHandle", wintypes.BOOL, wintypes.HANDLE)
_GetExitCodeProcess = _bind(
    _kernel32,
    "GetExitCodeProcess",
    wintypes.BOOL,
    wintypes.HANDLE,
    ctypes.POINTER(wintypes.DWORD),
)
_TerminateProcess = _bind(
    _kernel32, "TerminateProcess", wintypes.BOOL, wintypes.HANDLE, wintypes.UINT
)
_GetProcessTimes = _bind(
    _kernel32,
    "GetProcessTimes",
    wintypes.BOOL,
    wintypes.HANDLE,
    *([ctypes.POINTER(wintypes.FILETIME)] * 4),
)
_GetShortPathNameW = _bind(
    _kernel32,
    "GetShortPathNameW",
    wintypes.DWORD,
    wintypes.LPCWSTR,
    wintypes.LPWSTR,
    wintypes.DWORD,
)
_GetStdHandle = _bind(_kernel32, "GetStdHandle", wintypes.HANDLE, wintypes.DWORD)
_SetConsoleMode = _bind(_kernel32, "SetConsoleMode", wintypes.BOOL, wintypes.HANDLE, wintypes.DWORD)
_NtQueryInformationProcess = _bind(
    _ntdll,
    "NtQueryInformationProcess",
    ctypes.c_long,
    wintypes.HANDLE,
    ctypes.c_int,
    ctypes.c_void_p,
    wintypes.ULONG,
    ctypes.POINTER(wintypes.ULONG),
)


class Win32Error(OSError):
    """A Win32 call failed; `winerror` holds GetLastError()."""


# ---------------------------------------------------------------- credentials


def cred_read(target: str) -> bytes | None:
    """The blob of generic credential `target`; None when there is none."""
    pcred = _PCRED()
    if not _CredReadW(target, _CRED_TYPE_GENERIC, 0, ctypes.byref(pcred)):
        err = ctypes.get_last_error()
        if err == ERROR_NOT_FOUND:
            return None
        raise Win32Error(err, f"CredReadW failed with Win32 error {err}")
    try:
        cred = pcred.contents
        if not cred.CredentialBlob or cred.CredentialBlobSize == 0:
            return b""
        return ctypes.string_at(cred.CredentialBlob, cred.CredentialBlobSize)
    finally:
        _CredFree(pcred)


def cred_write(target: str, user: str, blob: bytes) -> None:
    buf = (ctypes.c_ubyte * max(len(blob), 1)).from_buffer_copy(blob or b"\0")
    cred = _CREDENTIAL()
    cred.Type = _CRED_TYPE_GENERIC
    cred.TargetName = target
    cred.CredentialBlobSize = len(blob)
    cred.CredentialBlob = ctypes.cast(buf, ctypes.POINTER(ctypes.c_ubyte))
    cred.Persist = _CRED_PERSIST_LOCAL_MACHINE
    cred.UserName = user
    if not _CredWriteW(ctypes.byref(cred), 0):
        err = ctypes.get_last_error()
        raise Win32Error(err, f"CredWriteW failed with Win32 error {err}")


def cred_delete(target: str) -> None:
    """Remove `target`; already absent is fine."""
    if not _CredDeleteW(target, _CRED_TYPE_GENERIC, 0):
        err = ctypes.get_last_error()
        if err != ERROR_NOT_FOUND:
            raise Win32Error(err, f"CredDeleteW failed with Win32 error {err}")


# ---------------------------------------------------------------- file locks


def lock_file(os_handle: int, exclusive: bool) -> bool:
    """Try to lock the first byte of the file; False when another holder conflicts."""
    flags = _LOCKFILE_FAIL_IMMEDIATELY | (_LOCKFILE_EXCLUSIVE_LOCK if exclusive else 0)
    return bool(_LockFileEx(os_handle, flags, 0, 1, 0, ctypes.byref(_OVERLAPPED())))


def unlock_file(os_handle: int) -> None:
    _UnlockFileEx(os_handle, 0, 1, 0, ctypes.byref(_OVERLAPPED()))


# ---------------------------------------------------------------- processes


class SnapshotRow(NamedTuple):
    pid: int
    ppid: int
    exe: str


def process_snapshot() -> list[SnapshotRow]:
    snap = _CreateToolhelp32Snapshot(_TH32CS_SNAPPROCESS, 0)
    if not snap or snap == _INVALID_HANDLE_VALUE:
        return []
    rows: list[SnapshotRow] = []
    try:
        entry = _PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(_PROCESSENTRY32W)
        ok = _Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            rows.append(
                SnapshotRow(
                    int(entry.th32ProcessID), int(entry.th32ParentProcessID), entry.szExeFile
                )
            )
            ok = _Process32NextW(snap, ctypes.byref(entry))
    finally:
        _CloseHandle(snap)
    return rows


class _Handle:
    """OpenProcess as a context manager; `handle` is None when the process cannot be opened."""

    def __init__(self, pid: int, access: int) -> None:
        self.handle = _OpenProcess(access, False, pid) if pid > 0 else None

    def __enter__(self) -> int | None:
        return self.handle or None

    def __exit__(self, *_exc: object) -> None:
        if self.handle:
            _CloseHandle(self.handle)


def process_alive(pid: int) -> bool:
    with _Handle(pid, _PROCESS_QUERY_LIMITED_INFORMATION) as handle:
        if handle is None:
            return False
        code = wintypes.DWORD(0)
        if not _GetExitCodeProcess(handle, ctypes.byref(code)):
            return False
        return code.value == _STILL_ACTIVE


def terminate_process(pid: int, exit_code: int = 1) -> bool:
    with _Handle(pid, _PROCESS_TERMINATE) as handle:
        return bool(handle) and bool(_TerminateProcess(handle, exit_code))


def process_start_time(pid: int) -> int | None:
    """Creation time as a FILETIME integer (100 ns ticks); None when unreadable."""
    with _Handle(pid, _PROCESS_QUERY_LIMITED_INFORMATION) as handle:
        if handle is None:
            return None
        created, exited, kernel, user = (wintypes.FILETIME() for _ in range(4))
        if not _GetProcessTimes(
            handle,
            ctypes.byref(created),
            ctypes.byref(exited),
            ctypes.byref(kernel),
            ctypes.byref(user),
        ):
            return None
        return (created.dwHighDateTime << 32) | created.dwLowDateTime


def process_command_line(pid: int) -> str | None:
    """The full command line of `pid` (Windows 8.1+); None when unreadable."""
    with _Handle(pid, _PROCESS_QUERY_LIMITED_INFORMATION) as handle:
        if handle is None:
            return None
        size = wintypes.ULONG(0)
        _NtQueryInformationProcess(
            handle, _PROCESS_COMMAND_LINE_INFORMATION, None, 0, ctypes.byref(size)
        )
        if size.value == 0:
            return None
        buf = ctypes.create_string_buffer(size.value)
        status = _NtQueryInformationProcess(
            handle, _PROCESS_COMMAND_LINE_INFORMATION, buf, size, ctypes.byref(size)
        )
        if status != 0:
            return None
        text = ctypes.cast(buf, ctypes.POINTER(_UnicodeString)).contents
        if not text.Buffer:
            return ""
        return ctypes.wstring_at(text.Buffer, text.Length // 2)


# ---------------------------------------------------------------- misc


def short_path(path: str) -> str:
    """The 8.3 form of an existing `path`; the path unchanged when none is available."""
    needed = _GetShortPathNameW(path, None, 0)
    if needed == 0:
        return path
    buf = ctypes.create_unicode_buffer(needed)
    if _GetShortPathNameW(path, buf, needed) == 0:
        return path
    return buf.value


class _VsFixedFileInfo(ctypes.Structure):
    _fields_ = [
        ("dwSignature", wintypes.DWORD),
        ("dwStrucVersion", wintypes.DWORD),
        ("dwFileVersionMS", wintypes.DWORD),
        ("dwFileVersionLS", wintypes.DWORD),
        ("dwProductVersionMS", wintypes.DWORD),
        ("dwProductVersionLS", wintypes.DWORD),
        ("dwFileFlagsMask", wintypes.DWORD),
        ("dwFileFlags", wintypes.DWORD),
        ("dwFileOS", wintypes.DWORD),
        ("dwFileType", wintypes.DWORD),
        ("dwFileSubtype", wintypes.DWORD),
        ("dwFileDateMS", wintypes.DWORD),
        ("dwFileDateLS", wintypes.DWORD),
    ]


_GetFileVersionInfoSizeW = _bind(
    _version,
    "GetFileVersionInfoSizeW",
    wintypes.DWORD,
    wintypes.LPCWSTR,
    ctypes.POINTER(wintypes.DWORD),
)
_GetFileVersionInfoW = _bind(
    _version,
    "GetFileVersionInfoW",
    wintypes.BOOL,
    wintypes.LPCWSTR,
    wintypes.DWORD,
    wintypes.DWORD,
    ctypes.c_void_p,
)
_VerQueryValueW = _bind(
    _version,
    "VerQueryValueW",
    wintypes.BOOL,
    ctypes.c_void_p,
    wintypes.LPCWSTR,
    ctypes.POINTER(ctypes.c_void_p),
    ctypes.POINTER(wintypes.UINT),
)


def file_version(path: str) -> str | None:
    """PE FileVersion of an executable (e.g. '2.34.0'); None when absent or unreadable."""
    dummy = wintypes.DWORD(0)
    size = _GetFileVersionInfoSizeW(path, ctypes.byref(dummy))
    if size == 0:
        return None
    buf = ctypes.create_string_buffer(size)
    if not _GetFileVersionInfoW(path, 0, size, buf):
        return None
    ptr = ctypes.c_void_p()
    length = wintypes.UINT(0)
    if not _VerQueryValueW(buf, "\\", ctypes.byref(ptr), ctypes.byref(length)):
        return None
    if not ptr.value or length.value < ctypes.sizeof(_VsFixedFileInfo):
        return None
    info = ctypes.cast(ptr, ctypes.POINTER(_VsFixedFileInfo)).contents
    major = (info.dwFileVersionMS >> 16) & 0xFFFF
    minor = info.dwFileVersionMS & 0xFFFF
    patch = (info.dwFileVersionLS >> 16) & 0xFFFF
    build = info.dwFileVersionLS & 0xFFFF
    return f"{major}.{minor}.{patch}.{build}" if build > 0 else f"{major}.{minor}.{patch}"


_STD_INPUT_HANDLE = 0xFFFFFFF6  # (DWORD)-10
_STD_OUTPUT_HANDLE = 0xFFFFFFF5  # (DWORD)-11
# PROCESSED | LINE | ECHO | INSERT | QUICK_EDIT | EXTENDED_FLAGS: cmd.exe's own defaults.
_SANE_INPUT_MODE = 0x0001 | 0x0002 | 0x0004 | 0x0020 | 0x0040 | 0x0080
# PROCESSED | WRAP_AT_EOL | VIRTUAL_TERMINAL_PROCESSING
_SANE_OUTPUT_MODE = 0x0001 | 0x0002 | 0x0004


def reset_console() -> None:
    _SetConsoleMode(_GetStdHandle(_STD_INPUT_HANDLE), _SANE_INPUT_MODE)
    _SetConsoleMode(_GetStdHandle(_STD_OUTPUT_HANDLE), _SANE_OUTPUT_MODE)
