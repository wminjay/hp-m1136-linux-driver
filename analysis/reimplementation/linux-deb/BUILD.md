# Build the independent M1136 package for Pi

This archive contains the corresponding sources and build script for the `m1136-independent` armhf Debian package. The binary package provides the CUPS filter and backend, SANE backend, USB libraries, and command-line tools. The package installs systemd unit files for optional CUPS and AirSane services. AirSane itself is a separate dependency of the optional scanning service.

Build on an armhf Pi with Python 3, GCC and G++ with C++17 support, `pkg-config`, `dpkg-deb`, CUPS and SANE development headers, and libusb 1.0.26 development files. The private CUPS PDF filter also uses Bookworm `libqpdf29` and the matching `libqpdf-dev` headers. Use the same compilers, headers, libraries, version, and timestamp as the reference build for a byte-for-byte comparison. Run from the extracted archive root and use the recorded release version and epoch.

```sh
python3 tools/build_m1136_linux_deb.py \
  --epoch "$release_epoch" --version "$release_version" \
  --output "./m1136-independent_${release_version}_armhf.deb"
```

When using extracted development packages, pass `--cups-include` and `--qpdf-include` with the corresponding `usr/include` directories. The filter links to `libcups.so.2` and `libqpdf.so.29` from the native runtime. The Debian package metadata records the runtime dependencies. The AirSane systemd unit uses the `saned` account. Its launcher prefers the installed companion at `/usr/lib/m1136-independent/airsaned-lineart` and otherwise uses `/usr/local/bin/airsaned`. The local scan configuration uses the printer's reviewed settings file and its digest, supplied separately by the administrator.

See the source headers for license notices and `driver_reimplementation/licenses/JBIG-GPL-2.0.txt` for the GNU GPL text accompanying the JBIG code. CUPS, SANE, libusb, and AirSane remain separate projects with their own license terms. The source archive contains the independent package code, configuration templates, and build recipe.

Starting with lab20, APT installs `fonts-arphic-uming` when recommendations are enabled. The installed CUPS UTF-8 text filter uses this font for its Han character mapping. If you install with `dpkg` or skip recommendations, install `fonts-arphic-uming` separately for Chinese plain-text output.

To select the independent services at boot, first complete `m1136-cutover activate` on printpi, then run `m1136-cutover enable-on-boot`. Use `m1136-cutover disable-on-boot` to restore the original boot configuration and before uninstalling or downgrading the package.

The `m1136-cutover` administration command switches the configured Pi to its independent CUPS and AirSane services for a maintenance window. Run `m1136-cutover activate` and `m1136-cutover rollback` as root after pausing client submissions. The switch requires a configured scanner template and an available AirSane executable. Service startup and package installation are separate operations.

The optional AirSane fixed 1200 dpi Gray8 ticket requires lineart11 and a SANE driver built with `--gray-1200-roi-candidate`. Before service activation an administrator can create `/etc/m1136-independent/airsane-fixed-gray-1200` as a root-owned regular file with mode `0644` and exact contents `1` followed by a newline. The AirSane launcher reads it at service start. Removing the file before the next activation disables the option. The ordinary capability response continues to describe the standard modes through 600 dpi.

The sealed capture verifier uses the system account database to locate UID 1000's `m1136-driver-builds` directory. The legacy scanner status check uses the verified AirSane process's IPv4 listener on port 8090. On hosts with multiple LAN listeners, an administrator can place a single IPv4 address in the root-owned `/etc/m1136-independent/legacy-scanner-address` file. The check requires a matching listener and a local route, queried with `ip` from the `iproute2` runtime dependency. The configured Pi's AirSane interface has one IPv4 address, so it needs no address file.
