#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Package a verified Pi build of the patched AirSane without replacing the shared daemon.
set -eu

if [ "$#" -ne 5 ]; then
    printf 'Usage: %s BINARY BINARY_SHA256 UPSTREAM_ARCHIVE PATCH OUTPUT_DEB\n' "$0" >&2
    exit 2
fi
binary=$(realpath -e -- "$1")
digest=$2
upstream=$(realpath -e -- "$3")
patch=$(realpath -e -- "$4")
output=$(realpath -m -- "$5")
case "$digest" in *[!0-9a-f]*) exit 2 ;; esac
test "${#digest}" -eq 64
test ! -e "$5" && test ! -L "$5"
test "$(dpkg --print-architecture)" = armhf
test "$(uname -m)" = armv6l
test "$(sha256sum "$binary" | cut -d ' ' -f 1)" = "$digest"
test "$(sha256sum "$upstream" | cut -d ' ' -f 1)" = '0cc662c39978daefa8cfcaa6627054afcb17de166614a0119be4230ad10f1f86'

package=m1136-independent-airsane-lineart
archive_root=SimulPiscator-AirSane-e96627a
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
payload="$stage/debian/$package"
doc="$payload/usr/share/doc/$package"
executable="$payload/usr/lib/m1136-independent/airsaned-lineart"
install -d -m 755 "$payload/DEBIAN" "$doc" "$(dirname "$executable")" "$stage/debian"
chmod 755 "$payload"
install -m 555 "$binary" "$executable"
install -m 644 "$upstream" "$doc/AirSane-v0.4.16.tar.gz"
install -m 644 "$patch" "$doc/lineart-v0.4.16.patch"
install -m 644 "$0" "$doc/build_m1136_airsane_deb.sh"
tar -xOf "$upstream" "$archive_root/LICENSE" > "$doc/LICENSE"
cat > "$doc/copyright" <<'COPYRIGHT'
AirSane v0.4.16, commit e96627ae7a85e700fbb353b23deacfba868869ad.
Upstream source and copyright notices are in AirSane-v0.4.16.tar.gz.
Source: https://github.com/SimulPiscator/AirSane
The lineart changes are provided under the GNU General Public License version 3.
The full GNU General Public License version 3 is in LICENSE.
COPYRIGHT
cat > "$doc/README" <<'README'
To rebuild the daemon from the corresponding source:
  tar -xzf AirSane-v0.4.16.tar.gz
  cd SimulPiscator-AirSane-e96627a
  patch -p1 < ../lineart-v0.4.16.patch
  cmake -S . -B build -DCMAKE_BUILD_TYPE=MinSizeRel
  cmake --build build --parallel 1

Use the Pi's SANE, Avahi, libusb, JPEG and PNG development packages.
The resulting build/airsaned can be packaged with the supplied script and its SHA-256.
The system AirSane executable and legacy service remain separate.
README

printf 'Source: %s\n\nPackage: %s\nArchitecture: armhf\n' "$package" "$package" > "$stage/debian/control"
dependencies=$(cd "$stage" && dpkg-shlibdeps -O -e"$executable")
case "$dependencies" in
    shlibs:Depends=*) dependencies=${dependencies#shlibs:Depends=} ;;
    *) exit 1 ;;
esac
test -n "$dependencies"
cat > "$payload/DEBIAN/control" <<CONTROL
Package: $package
Version: 0.4.16+lineart1
Architecture: armhf
Section: utils
Priority: optional
Maintainer: M1136 Power Research
Depends: m1136-independent (>= 0.1.0~lab24), $dependencies
Description: AirSane with eSCL lineart for the independent M1136 service
 Installs a dedicated AirSane executable and its corresponding source.
CONTROL
(cd "$payload" && find usr -type f -print0 | sort -z | xargs -0 md5sum > DEBIAN/md5sums)
dpkg-deb --root-owner-group -Zgzip --uniform-compression --build "$payload" "$output"
