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
- PseudoConsole / pseudo_console_supported: 在伪控制台（ConPTY）里启动子进程
[POS] Win32 绑定。osapi 包内唯一直接调用 Win32 API 的地方，函数签名全部显式声明以适配 64 位句柄。
"""

from __future__ import annotations

import ctypes
import sys
import threading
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


# ---------------------------------------------------------------- pseudo console (ConPTY)
#
# agy reads a pasted authorization code only from a real console: on plain pipes it ignores
# stdin. A pseudo console (Windows 10 1809+) gives it one while we hold both ends.


class _COORD(ctypes.Structure):
    _fields_ = [("X", ctypes.c_short), ("Y", ctypes.c_short)]


class _STARTUPINFOW(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("lpReserved", wintypes.LPWSTR),
        ("lpDesktop", wintypes.LPWSTR),
        ("lpTitle", wintypes.LPWSTR),
        ("dwX", wintypes.DWORD),
        ("dwY", wintypes.DWORD),
        ("dwXSize", wintypes.DWORD),
        ("dwYSize", wintypes.DWORD),
        ("dwXCountChars", wintypes.DWORD),
        ("dwYCountChars", wintypes.DWORD),
        ("dwFillAttribute", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("wShowWindow", wintypes.WORD),
        ("cbReserved2", wintypes.WORD),
        ("lpReserved2", ctypes.c_void_p),
        ("hStdInput", wintypes.HANDLE),
        ("hStdOutput", wintypes.HANDLE),
        ("hStdError", wintypes.HANDLE),
    ]


class _STARTUPINFOEXW(ctypes.Structure):
    _fields_ = [("StartupInfo", _STARTUPINFOW), ("lpAttributeList", ctypes.c_void_p)]


class _ProcessInformation(ctypes.Structure):  # PROCESS_INFORMATION
    _fields_ = [
        ("hProcess", wintypes.HANDLE),
        ("hThread", wintypes.HANDLE),
        ("dwProcessId", wintypes.DWORD),
        ("dwThreadId", wintypes.DWORD),
    ]


_EXTENDED_STARTUPINFO_PRESENT = 0x00080000
_CREATE_UNICODE_ENVIRONMENT = 0x00000400
_STARTF_USESTDHANDLES = 0x00000100
_PROC_THREAD_ATTRIBUTE_PSEUDOCONSOLE = 0x00020016
_INFINITE = 0xFFFFFFFF

_CreatePipe = _bind(
    _kernel32,
    "CreatePipe",
    wintypes.BOOL,
    ctypes.POINTER(wintypes.HANDLE),
    ctypes.POINTER(wintypes.HANDLE),
    ctypes.c_void_p,
    wintypes.DWORD,
)
_InitializeProcThreadAttributeList = _bind(
    _kernel32,
    "InitializeProcThreadAttributeList",
    wintypes.BOOL,
    ctypes.c_void_p,
    wintypes.DWORD,
    wintypes.DWORD,
    ctypes.POINTER(ctypes.c_size_t),
)
_UpdateProcThreadAttribute = _bind(
    _kernel32,
    "UpdateProcThreadAttribute",
    wintypes.BOOL,
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.c_size_t,
    ctypes.c_void_p,
    ctypes.c_size_t,
    ctypes.c_void_p,
    ctypes.c_void_p,
)
_DeleteProcThreadAttributeList = _bind(
    _kernel32, "DeleteProcThreadAttributeList", None, ctypes.c_void_p
)
_CreateProcessW = _bind(
    _kernel32,
    "CreateProcessW",
    wintypes.BOOL,
    wintypes.LPCWSTR,
    wintypes.LPWSTR,
    ctypes.c_void_p,
    ctypes.c_void_p,
    wintypes.BOOL,
    wintypes.DWORD,
    ctypes.c_void_p,
    wintypes.LPCWSTR,
    ctypes.POINTER(_STARTUPINFOEXW),
    ctypes.POINTER(_ProcessInformation),
)
_WaitForSingleObject = _bind(
    _kernel32, "WaitForSingleObject", wintypes.DWORD, wintypes.HANDLE, wintypes.DWORD
)
try:
    _CreatePseudoConsole: ctypes._CFuncPtr | None = _bind(
        _kernel32,
        "CreatePseudoConsole",
        ctypes.c_long,  # HRESULT
        _COORD,
        wintypes.HANDLE,
        wintypes.HANDLE,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.HANDLE),
    )
    _ClosePseudoConsole: ctypes._CFuncPtr | None = _bind(
        _kernel32, "ClosePseudoConsole", None, wintypes.HANDLE
    )
except AttributeError:  # pragma: no cover - Windows older than 10 1809
    _CreatePseudoConsole = None
    _ClosePseudoConsole = None


def pseudo_console_supported() -> bool:
    return _CreatePseudoConsole is not None


def _pipe() -> tuple[int, int]:
    read, write = wintypes.HANDLE(), wintypes.HANDLE()
    if not _CreatePipe(ctypes.byref(read), ctypes.byref(write), None, 0):
        err = ctypes.get_last_error()
        raise Win32Error(err, f"CreatePipe failed with Win32 error {err}")
    return int(read.value or 0), int(write.value or 0)


def _environment_block(env: dict[str, str]) -> ctypes.Array[ctypes.c_wchar]:
    # Sorted case-insensitively, each "k=v\0", the whole block ending in an extra "\0".
    text = "".join(f"{k}={v}\0" for k, v in sorted(env.items(), key=lambda kv: kv[0].upper()))
    return ctypes.create_unicode_buffer(text + "\0")


class PseudoConsole:
    """A child process attached to its own pseudo console.

    `input_handle` / `output_handle` are our ends of the console's pipes (raw Win32 handles;
    the caller owns them once the object is built). Output reaches end-of-file only when the
    console is closed, so `wait_and_close` is what turns the child's exit into EOF.
    """

    def __init__(self, command_line: str, env: dict[str, str], cols: int, rows: int) -> None:
        if _CreatePseudoConsole is None or _ClosePseudoConsole is None:
            raise Win32Error(0, "pseudo consoles need Windows 10 1809 or later")
        self._lock = threading.Lock()
        self._closed = False
        self._process = 0
        in_read, self.input_handle = _pipe()
        self.output_handle, out_write = _pipe()
        self._hpc = wintypes.HANDLE()
        size = _COORD(cols, rows)
        hr = _CreatePseudoConsole(size, in_read, out_write, 0, ctypes.byref(self._hpc))
        # The console keeps its own references to these two ends.
        _CloseHandle(in_read)
        _CloseHandle(out_write)
        if hr != 0:
            _CloseHandle(self.input_handle)
            _CloseHandle(self.output_handle)
            raise Win32Error(0, f"CreatePseudoConsole failed with HRESULT {hr & 0xFFFFFFFF:#x}")
        try:
            self._process, self.pid = self._start(command_line, env)
        except Exception:
            self.close()
            _CloseHandle(self.input_handle)
            _CloseHandle(self.output_handle)
            raise

    def _start(self, command_line: str, env: dict[str, str]) -> tuple[int, int]:
        size = ctypes.c_size_t(0)
        _InitializeProcThreadAttributeList(None, 1, 0, ctypes.byref(size))
        attrs = ctypes.create_string_buffer(size.value)
        if not _InitializeProcThreadAttributeList(attrs, 1, 0, ctypes.byref(size)):
            err = ctypes.get_last_error()
            raise Win32Error(err, f"InitializeProcThreadAttributeList failed ({err})")
        try:
            if not _UpdateProcThreadAttribute(
                attrs,
                0,
                _PROC_THREAD_ATTRIBUTE_PSEUDOCONSOLE,
                self._hpc,
                ctypes.sizeof(wintypes.HANDLE),
                None,
                None,
            ):
                err = ctypes.get_last_error()
                raise Win32Error(err, f"UpdateProcThreadAttribute failed ({err})")
            info = _STARTUPINFOEXW()
            info.StartupInfo.cb = ctypes.sizeof(_STARTUPINFOEXW)
            # Null std handles: otherwise a parent whose own stdio is redirected (the desktop
            # app drives agy-core over pipes) hands those to the child instead of the console.
            info.StartupInfo.dwFlags = _STARTF_USESTDHANDLES
            info.lpAttributeList = ctypes.cast(attrs, ctypes.c_void_p)
            proc = _ProcessInformation()
            if not _CreateProcessW(
                None,
                ctypes.create_unicode_buffer(command_line),
                None,
                None,
                False,
                _EXTENDED_STARTUPINFO_PRESENT | _CREATE_UNICODE_ENVIRONMENT,
                _environment_block(env),
                None,
                ctypes.byref(info),
                ctypes.byref(proc),
            ):
                err = ctypes.get_last_error()
                raise Win32Error(err, f"CreateProcessW failed with Win32 error {err}")
            _CloseHandle(proc.hThread)
            return int(proc.hProcess), int(proc.dwProcessId)
        finally:
            _DeleteProcThreadAttributeList(attrs)

    def wait_and_close(self) -> None:
        """Block until the child exits, then close the console (its output then hits EOF)."""
        if self._process:
            _WaitForSingleObject(self._process, _INFINITE)
            _CloseHandle(self._process)
            self._process = 0
        self.close()

    def close(self) -> None:
        """Close the console (ending anything still attached to it). Safe to call twice."""
        with self._lock:
            if self._closed:
                return
            self._closed = True
        if _ClosePseudoConsole is not None:
            _ClosePseudoConsole(self._hpc)
