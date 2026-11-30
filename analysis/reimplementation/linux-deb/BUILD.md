# Build the independent M1136 package for Pi

This archive contains the corresponding sources and build script for the `m1136-independent` armhf Debian package. The binary package provides the CUPS filter and backend, SANE backend, USB libraries, and command-line tools. The package installs systemd unit files for optional CUPS and AirSane services. AirSane itself is a separate dependency of the optional scanning service.

Build on an armhf Pi with Python 3, a C compiler, `pkg-config`, `dpkg-deb`, CUPS and SANE development headers, and libusb 1.0.26 development files. Use the same compiler, headers, libraries, version, and timestamp as the reference build for a byte-for-byte comparison. Run from the extracted archive root. The command below reproduces lab15. For a later archive, use its recorded version and epoch.

```sh
python3 tools/build_m1136_linux_deb.py \
  --epoch 1795945172 --version '0.1.0~lab15' \
  --output './m1136-independent_0.1.0~lab15_armhf.deb'
```

The reference build used GCC 12.2.0, CUPS 2.4.2 (`2.4.2-3+deb12u9`), SANE 1.2.1, libusb 1.0.26, and dpkg 1.22.22. It passed `--cups-include` pointing at `usr/include` in the extracted CUPS development packages. The Debian package metadata records the runtime dependencies. The AirSane systemd unit calls `/usr/local/bin/airsaned` and uses the `saned` account. The local scan configuration uses the printer's reviewed settings file and its digest, supplied separately by the administrator.

See the source headers for license notices and `driver_reimplementation/licenses/JBIG-GPL-2.0.txt` for the GNU GPL text accompanying the JBIG code. CUPS, SANE, libusb, and AirSane remain separate projects with their own license terms. The source archive contains the independent package code, configuration templates, and build recipe.

Starting with lab20, APT installs `fonts-arphic-uming` when recommendations are enabled. The installed CUPS UTF-8 text filter uses this font for its Han character mapping. If you install with `dpkg` or skip recommendations, install `fonts-arphic-uming` separately for Chinese plain-text output.

To select the independent services at boot, first complete `m1136-cutover activate` on printpi, then run `m1136-cutover enable-on-boot`. Use `m1136-cutover disable-on-boot` to restore the original boot configuration and before uninstalling or downgrading the package.

The `m1136-cutover` administration command switches the configured Pi to its independent CUPS and AirSane services for a maintenance window. Run `m1136-cutover activate` and `m1136-cutover rollback` as root after pausing client submissions. The switch requires a configured scanner template and an available AirSane executable. Service startup and package installation are separate operations.
