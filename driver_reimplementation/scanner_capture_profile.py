# SPDX-License-Identifier: GPL-2.0-or-later
"""Provisional budgets for the opt-in 600 dpi RGB flatbed candidate."""
import os


MIB = 1024 * 1024
NAME = 'full-platen-600-rgb-v1'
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


def configure_1200_selected(profile, mode, dpi, rect):
    if profile != CONFIGURE_1200:
        return False
    if mode != 'Gray8' or type(dpi) is not int or dpi != 1200 or tuple(rect) != CONFIGURE_1200_RECT:
        raise ValueError('1200 dpi configuration requires the fixed Gray8 one-inch ROI')
    return True


def selected(profile, mode, dpi, rect):
    if profile is None:
        return False
    if profile != NAME or mode != 'RGB8' or dpi != 600 or tuple(rect) != RECT:
        raise ValueError('Full platen candidate requires the exact 600 dpi RGB8 flatbed request')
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
