# SPDX-License-Identifier: GPL-2.0-or-later
"""Fixed requests and provisional budgets for opt-in scan qualifications."""
import os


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


def require_capture_space(parent):
    fd = os.open(parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        filesystem = os.fstatvfs(fd)
        if filesystem.f_bavail * filesystem.f_frsize < FREE_BYTES or filesystem.f_favail < FREE_INODES:
            raise OSError('Insufficient local space or inodes for full platen scan evidence')
    finally:
        os.close(fd)
