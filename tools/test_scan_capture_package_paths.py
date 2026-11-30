"""Offline verification of the sealed scan package's configured build root."""

import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools import scan_capture_package as package


class PackagePath(unittest.TestCase):
    def test_existing_inventory_and_pins_under_configured_home(self):
        files = {name: name.encode() for name in package.FILES}
        plan = {"capture": {"mode": "Gray8", "resolution_dpi": 150, "rect": [0, 0, 100, 100]}}
        raw = package.manifest(files, plan)
        pin = hashlib.sha256(raw).hexdigest()
        real_fstat = os.fstat

        def fstat(fd):
            observed = real_fstat(fd)
            fields = "mode nlink size dev ino mtime_ns ctime_ns".split()
            return SimpleNamespace(
                st_uid=1000, st_gid=1000,
                **{f"st_{name}": getattr(observed, f"st_{name}") for name in fields},
            )

        with TemporaryDirectory() as directory:
            home = Path(directory).resolve() / "alternate-local-home"
            build_root = home / "m1136-driver-builds"
            path = build_root / "scan-capture-package-20261130-120000-abcdef"
            path.mkdir(mode=0o700, parents=True)
            for name, data in {**files, "package.json": raw}.items():
                target = path / name
                target.parent.mkdir(mode=0o700, exist_ok=True)
                target.write_bytes(data)
                target.chmod(0o500 if name.endswith(".so") else 0o400)
            with patch.object(package.pwd, "getpwuid", return_value=SimpleNamespace(pw_dir=str(home))) as account, \
                 patch.object(package.os, "fstat", side_effect=fstat):
                self.assertEqual(package.verify(path, pin), json.loads(raw))
                account.assert_called_once_with(1000)
                with self.assertRaisesRegex(ValueError, "independently pinned"):
                    package.verify(path, "0" * 64)
                with self.assertRaisesRegex(ValueError, "fixed capture package path"):
                    package.verify(path.parent.parent / path.name, pin)
                alternate = path.with_name("scan-capture-package-20261130-120000-123456")
                alternate.symlink_to(path)
                with self.assertRaisesRegex(ValueError, "fixed capture package path"):
                    package.verify(alternate, pin)
                with self.assertRaisesRegex(ValueError, "unexpected package entry"):
                    (path / "root-control").mkdir()
                    package.verify(path, pin)
                self.assertEqual(package.verify(path, pin, allow_control=True), json.loads(raw))
                account.return_value = SimpleNamespace(pw_dir="relative")
                with self.assertRaisesRegex(ValueError, "fixed capture package path"):
                    package.verify(path, pin)
                account.side_effect = KeyError
                with self.assertRaisesRegex(ValueError, "capture account is missing"):
                    package.verify(path, pin)


if __name__ == "__main__":
    unittest.main()
