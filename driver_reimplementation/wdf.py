"""Offline KMDF name/path construction and bounded UTF-16 string operations.

Behavioral cores, not a co-installer or Windows ABI shim. No filesystem writes,
registry changes, service installation, or native security-cookie emulation.
The Windows directory API is injected, not called on the host.
"""
from dataclasses import dataclass, field
from typing import Protocol
from .loader import uint32

SUCCESS = 0
ERROR_INVALID_DATA = 13
ERROR_INVALID_PARAMETER = 87
ERROR_BUFFER_OVERFLOW = 111
ERROR_INSUFFICIENT_BUFFER = 122
STRSAFE_MAX_CCH = 0x7fffffff


class UnspecifiedOriginalBehavior(ValueError):
    """An undefined/unmodeled native buffer case, not an invented Win32 status."""


def c_string(value: str) -> str:
    return value.split('\0', 1)[0]


def utf16_bytes(value: str) -> bytes:
    return c_string(value).encode('utf-16le', errors='surrogatepass')


def utf16_units(value: str) -> int:
    return len(utf16_bytes(value)) // 2


def utf16_prefix(value: str, units: int) -> str:
    return utf16_bytes(value)[:units*2].decode('utf-16le', errors='surrogatepass')


@dataclass
class WideBuffer:
    """Logical, NUL-terminated WCHAR buffer; capacity includes the terminator.

    Stores only initialized text, never allocates `capacity` bytes. Copy/append
    return success booleans, not HRESULTs. On ordinary insufficient capacity,
    preserve the truncated prefix as StringCch* without extended flags does.
    """
    capacity: int
    text: str = ''

    def __post_init__(self):
        uint32(self.capacity)
        self.text = c_string(self.text)
        if self.text and utf16_units(self.text) >= self.capacity:
            raise ValueError('Initial string does not fit its buffer')

    def clear(self):
        self.text = ''

    def copy(self, value: str) -> bool:
        if not 0 < self.capacity <= STRSAFE_MAX_CCH:
            return False
        raw = utf16_bytes(value)
        limit = (self.capacity-1)*2
        self.text = raw[:limit].decode('utf-16le', errors='surrogatepass')
        return len(raw) <= limit

    def append(self, value: str) -> bool:
        return self.copy(self.text + c_string(value))


def base36(value: int) -> str:
    uint32(value)
    alphabet = '0123456789abcdefghijklmnopqrstuvwxyz'
    digits = []
    while value:
        value, remainder = divmod(value, 36)
        digits.append(alphabet[remainder])
    return ''.join(reversed(digits)) if digits else '0'


def write_version_base36(major: int, minor: int, output: WideBuffer | None) -> int:
    """Core of 0x0200b95f: pad major to >=2 digits, minor to exactly 3.

    Values requiring >=6 base-36 digits overrun native temporary buffers. They
    are explicitly outside this model, not silently reported as compatible.
    """
    if output is None or output.capacity == 0:
        return ERROR_BUFFER_OVERFLOW
    major_text, minor_text = base36(major), base36(minor)
    if len(major_text) >= 6 or len(minor_text) >= 6:
        raise UnspecifiedOriginalBehavior('Version exceeds studied native temporary-buffer domain')
    output.clear()
    if not output.copy(major_text.zfill(2)):
        return ERROR_BUFFER_OVERFLOW
    if len(minor_text) > 3:
        return ERROR_INVALID_PARAMETER
    return SUCCESS if output.append(minor_text.zfill(3)) else ERROR_BUFFER_OVERFLOW


def major_version_prefix(encoded: str, mode: int = 2) -> str:
    """0x0200bc2c selection rule, not a version-string grammar validator."""
    uint32(mode)
    prefix = utf16_prefix(encoded, 2)
    return prefix[1:] if mode == 1 and prefix.startswith('0') else prefix


def write_driver_base_name(encoded: str, output: WideBuffer | None) -> int:
    # 0x0200c285 uses mode 2 and concatenates wdf + first two WCHARs + 000.
    if output is None or output.capacity == 0:
        return ERROR_INVALID_PARAMETER
    output.clear()
    text = 'wdf' + major_version_prefix(encoded, 2) + '000'
    return SUCCESS if output.copy(text) else ERROR_BUFFER_OVERFLOW


class WindowsDirectoryAPI(Protocol):
    def __call__(self, output: WideBuffer) -> tuple[int, int]:
        """Mutate output and return (GetWindowsDirectoryW count, last error).

        Injected provider owns API semantics, including insufficient-buffer
        uncertainty. A positive count is not by itself proof that text fits.
        """
        ...


@dataclass(frozen=True)
class StaticWindowsDirectory:
    """Synthetic API input. Never obtains the real host Windows directory."""
    directory: str | None = 'C:\\Windows'
    last_error: int = 5

    def __call__(self, output: WideBuffer) -> tuple[int, int]:
        if self.directory is None:
            return 0, uint32(self.last_error)
        count = utf16_units(self.directory)
        if count >= output.capacity:
            # The original helper only checks count == 0, not count >= capacity.
            # Win32 leaves insufficient-buffer contents unspecified. Do not
            # fabricate deterministic path text or a native return code here.
            raise UnspecifiedOriginalBehavior('GetWindowsDirectoryW buffer too small; contents unspecified')
        if not output.copy(self.directory):
            raise UnspecifiedOriginalBehavior('Unmodeled Windows-directory capacity')
        return count, 0


def write_drivers_directory(output: WideBuffer | None, api: WindowsDirectoryAPI) -> int:
    # 0x0200c216: null pointer returns 13, unlike the top-level function's 87.
    if output is None:
        return ERROR_INVALID_DATA
    count, error = api(output)
    uint32(count)
    uint32(error)
    if count == 0:
        return error
    return SUCCESS if output.append('\\system32\\drivers\\') else ERROR_INSUFFICIENT_BUFFER


class PathServices(Protocol):
    def write_version(self, output: WideBuffer) -> int: ...
    def write_base_name(self, encoded: str, output: WideBuffer) -> int: ...
    def write_directory(self, output: WideBuffer) -> int: ...


@dataclass
class StaticPathServices:
    major: int = 1
    minor: int = 9
    windows_api: WindowsDirectoryAPI = field(default_factory=StaticWindowsDirectory)

    def write_version(self, output):
        return write_version_base36(self.major, self.minor, output)

    def write_base_name(self, encoded, output):
        return write_driver_base_name(encoded, output)

    def write_directory(self, output):
        return write_drivers_directory(output, self.windows_api)


def build_driver_path(output: WideBuffer | None, services: PathServices) -> int:
    """Core of 0x0200c509: propagate helper errors and retain partial output.

    Native logging, pointer faults, stack corruption and Windows installation
    are not implemented. Helper failure tests use explicit injected services.
    """
    if output is None or output.capacity == 0:
        return ERROR_INVALID_PARAMETER
    output.clear()
    version = WideBuffer(15)
    name = WideBuffer(260)
    status = services.write_version(version)
    if status != SUCCESS:
        return status
    status = services.write_base_name(version.text, name)
    if status != SUCCESS:
        return status
    if not name.append('.sys'):
        return ERROR_BUFFER_OVERFLOW
    status = services.write_directory(output)
    if status != SUCCESS:
        return status
    return SUCCESS if output.append(name.text) else ERROR_BUFFER_OVERFLOW
