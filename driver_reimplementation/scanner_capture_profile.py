# SPDX-License-Identifier: GPL-2.0-or-later
"""Fixed requests and provisional budgets for opt-in scan qualifications."""
import os
from dataclasses import dataclass


MIB = 1024 * 1024
NAME = 'full-platen-600-rgb-v1'
GRAY_NAME = 'full-platen-600-gray-v1'
MODES = {NAME: 'RGB8', GRAY_NAME: 'Gray8'}
RECT = (0, 0, 1169, 850)
MIN_WIDTH, MAX_WIDTH = 5000, 5200
MIN_ROWS, MAX_ROWS = 6900, 7100
MAX_STRIDE = 5632
PIXELS = 36 * MIB
TOTAL_MS = 600_000
WIRE_BYTES = 128 * MIB
NATIVE_BYTES = 256 * MIB
NATIVE_CALLS = 16896
FRAME_PAYLOAD = MIB
FRAMES = 8192
IMAGE_BYTES = 112 * MIB
ARTIFACT_BYTES = 400 * MIB
ARTIFACTS = 32768
EVENT_BYTES = 16 * MIB
MANIFEST_BYTES = 8 * MIB
FREE_BYTES = 576 * MIB
FREE_INODES = 34000

CONFIGURE_1200 = 'gray-1200-roi-configure-v1'
CONFIGURE_1200_RECT = (100, 100, 200, 200)
CONFIGURE_1200_NATIVE_BYTES = 128 * 1024
CONFIGURE_1200_NATIVE_CALLS = 256
CAPTURE_1200 = 'gray-1200-roi-capture-v1'
SERVICE_1200 = 'gray-1200-roi-service-v1'
CAPTURE_1200_MAX_SIDE = 1280
CAPTURE_1200_MAX_STRIDE = 1536
CAPTURE_1200_PIXELS = CAPTURE_1200_MAX_SIDE ** 2
CAPTURE_1200_WIRE_BYTES = 4 * MIB
CAPTURE_1200_NATIVE_BYTES = 8 * MIB
CAPTURE_1200_NATIVE_CALLS = 2048


@dataclass(frozen=True)
class ArchiveBudget:
    image_bytes: int
    total_bytes: int
    entries: int
    event_bytes: int
    manifest_bytes: int
    free_bytes: int
    free_inodes: int


@dataclass(frozen=True)
class Reviewed1200:
    configuration: str | None
    capture: str
    mode: str
    rect: tuple[int, int, int, int]
    set_sha256: str
    max_width: int
    max_rows: int
    max_stride: int
    wire_bytes: int
    native_bytes: int
    native_calls: int
    legacy_template_policy: bool = False
    first_image_ms: int = 0
    min_width: int = 1
    min_rows: int = 1
    max_frames: int = FRAMES
    total_ms: int | None = None
    archive: ArchiveBudget | None = None
    region: str = 'one-inch ROI'

    @property
    def pixels(self):
        return self.max_width * self.max_rows

    def check(self, mode, dpi, rect):
        if mode != self.mode or type(dpi) is not int or dpi != 1200 or tuple(rect) != self.rect:
            raise ValueError(f'1200 dpi profile requires the fixed {self.mode} {self.region}')
        return self

    def geometry_ok(self, width, rows):
        return self.min_width <= width <= self.max_width and self.min_rows <= rows <= self.max_rows


# The sealed Gray8 path checks its own reviewed template in the caller.
GRAY_1200 = Reviewed1200(
    CONFIGURE_1200, CAPTURE_1200, 'Gray8', CONFIGURE_1200_RECT,
    '0f39c347283ea86c02564aac6139fc00e2178d07f35984a53bd45c3f841d961d',
    CAPTURE_1200_MAX_SIDE, CAPTURE_1200_MAX_SIDE, CAPTURE_1200_MAX_STRIDE,
    CAPTURE_1200_WIRE_BYTES, CAPTURE_1200_NATIVE_BYTES, CAPTURE_1200_NATIVE_CALLS,
    legacy_template_policy=True,
)
RGB_1200 = Reviewed1200(
    'rgb-1200-roi-configure-v1', 'rgb-1200-roi-capture-v1', 'RGB8', CONFIGURE_1200_RECT,
    '39471b238dc6facbfcb1c69b690491abadb041c43d9a3704b4b87a5c4dee0962',
    1280, 1280, 1536, 8 * MIB, 16 * MIB, 2048,
    first_image_ms=90_000,
)
CAPTURES_1200 = {item.capture: item for item in (GRAY_1200, RGB_1200)}
# Strip acquisition remains model-only. Configuration can be inspected without START.
GRAY_1200_STRIP = Reviewed1200(
    'gray-1200-right-strip-configure-v1', 'gray-1200-right-strip-capture-v1',
    'Gray8', (0, 750, 1169, 850),
    'f12906acdc622a9d7639e9f4f34415746cff2c7a8534e7d1dee6af807d971056',
    1280, 14200, 1536, 24 * MIB, 64 * MIB, 4096,
    min_width=1100, min_rows=13800, max_frames=4096, total_ms=300_000, region='right-edge strip',
    archive=ArchiveBudget(18 * MIB, 80 * MIB, 8512, 6 * MIB, 2 * MIB, 160 * MIB, 8600),
)
RGB_1200_STRIP = Reviewed1200(
    'rgb-1200-bottom-strip-configure-v1', 'rgb-1200-bottom-strip-capture-v1',
    'RGB8', (1069, 0, 1169, 850),
    'bf5769ac2f5bf2a238bdec89766b853cc5ca83c9427de55f3b37b8859710284e',
    10400, 1280, 11264, 44 * MIB, 64 * MIB, 4096,
    first_image_ms=90_000, min_width=10000, min_rows=1100, max_frames=4096, total_ms=480_000,
    archive=ArchiveBudget(40 * MIB, 144 * MIB, 8512, 6 * MIB, 2 * MIB, 240 * MIB, 8600),
    region='bottom strip',
)
STRIP_CONFIGURATIONS_1200 = {item.configuration: item for item in (GRAY_1200_STRIP, RGB_1200_STRIP)}
CONFIGURATIONS_1200 = {
    GRAY_1200.configuration: GRAY_1200,
    RGB_1200.configuration: RGB_1200,
    **STRIP_CONFIGURATIONS_1200,
}
ACQUISITIONS_1200 = {
    **CAPTURES_1200,
    GRAY_1200_STRIP.capture: GRAY_1200_STRIP,
    RGB_1200_STRIP.capture: RGB_1200_STRIP,
}


def reviewed_1200(profiles, name, mode, dpi, rect):
    candidate = profiles.get(name) if isinstance(name, str) else None
    return candidate.check(mode, dpi, rect) if candidate else None


def configure_1200_selected(profile, mode, dpi, rect):
    return _gray_1200_selected(CONFIGURE_1200, profile, mode, dpi, rect)


def capture_1200_selected(profile, mode, dpi, rect):
    return _gray_1200_selected(CAPTURE_1200, profile, mode, dpi, rect)


def _gray_1200_selected(name, profile, mode, dpi, rect):
    if profile != name:
        return False
    if mode != 'Gray8' or type(dpi) is not int or dpi != 1200 or tuple(rect) != CONFIGURE_1200_RECT:
        raise ValueError('1200 dpi profile requires the fixed Gray8 one-inch ROI')
    return True


def selected(profile, mode, dpi, rect):
    if profile is None:
        return False
    if not isinstance(profile, str) or profile not in MODES or mode != MODES[profile] or dpi != 600 or tuple(rect) != RECT:
        raise ValueError('Full platen candidate requires the exact 600 dpi flatbed request in its profile mode')
    return True


def geometry_ok(width, rows):
    return MIN_WIDTH <= width <= MAX_WIDTH and MIN_ROWS <= rows <= MAX_ROWS and width * rows <= PIXELS


def require_capture_space(parent, *, archive=None):
    fd = os.open(parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        filesystem = os.fstatvfs(fd)
        free_bytes, free_inodes = FREE_BYTES, FREE_INODES
        if archive is not None:
            # Archive inventory plus the simultaneous unnamed raster, per-file
            # block rounding, and room for directory blocks and metadata.
            free_bytes = max(archive.free_bytes, archive.total_bytes + archive.image_bytes +
                             (archive.entries + 2) * filesystem.f_frsize + 8 * MIB)
            free_inodes = archive.free_inodes
        if filesystem.f_bavail * filesystem.f_frsize < free_bytes or filesystem.f_favail < free_inodes:
            scope = '1200 dpi strip' if archive is not None else 'full platen'
            raise OSError(f'Insufficient local space or inodes for {scope} scan evidence')
    finally:
        os.close(fd)
