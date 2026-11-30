#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Package a verified Pi build of the patched AirSane without replacing the shared daemon.
set -eu

if [ "$#" -lt 6 ] || [ "$#" -gt 13 ]; then
    printf 'Usage: %s BINARY BINARY_SHA256 UPSTREAM_ARCHIVE LINEART_PATCH GEOMETRY_PATCH OUTPUT_DEB [PROCESSING_PATCH [CANCEL_PATCH [STATUS_PATCH [IMPLICIT_REGION_PATCH [EXACT_DOCUMENT_PATCH [EXPLICIT_REGION_PATCH [TONE_PATCH]]]]]]]\n' "$0" >&2
    exit 2
fi
binary=$(realpath -e -- "$1")
digest=$2
upstream=$(realpath -e -- "$3")
lineart_patch=$(realpath -e -- "$4")
geometry_patch=$(realpath -e -- "$5")
output=$(realpath -m -- "$6")
version=0.4.16+lineart2
minimum_driver=0.1.0~lab24
description='AirSane with eSCL lineart and fixed-point scan geometry'
if [ "$#" -ge 7 ]; then
    processing_patch=$(realpath -e -- "$7")
    version=0.4.16+lineart3
    description='AirSane with eSCL lineart, fixed-point geometry and scan progress'
fi
if [ "$#" -ge 8 ]; then
    cancel_patch=$(realpath -e -- "$8")
    version=0.4.16+lineart4
    minimum_driver=0.1.0~lab33
    description='AirSane with eSCL lineart, fixed-point geometry, scan progress and cancellation'
fi
if [ "$#" -ge 9 ]; then
    status_patch=$(realpath -e -- "$9")
    version=0.4.16+lineart5
    description='AirSane with eSCL lineart, fixed-point geometry, scan progress, cancellation and synchronized status'
fi
if [ "$#" -ge 10 ]; then
    implicit_region_patch=$(realpath -e -- "${10}")
    version=0.4.16+lineart6
    minimum_driver=0.1.0~lab36
    description='AirSane with eSCL lineart, scan progress, cancellation and resolution-aware scan regions'
fi
if [ "$#" -ge 11 ]; then
    exact_document_patch=$(realpath -e -- "${11}")
    version=0.4.16+lineart7
    description='AirSane with eSCL lineart, scan progress and verified document staging'
fi
if [ "$#" -ge 12 ]; then
    explicit_region_patch=$(realpath -e -- "${12}")
    version=0.4.16+lineart8
    description='AirSane with eSCL lineart, verified document staging and explicit M1136 scan region validation'
fi
if [ "$#" -eq 13 ]; then
    tone_patch=$(realpath -e -- "${13}")
    version=0.4.16+lineart9
    minimum_driver=0.1.0~lab54
    description='AirSane with eSCL lineart, verified document staging and M1136 brightness and contrast'
fi
case "$digest" in *[!0-9a-f]*) exit 2 ;; esac
test "${#digest}" -eq 64
test ! -e "$6" && test ! -L "$6"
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
install -m 644 "$lineart_patch" "$doc/lineart-v0.4.16.patch"
install -m 644 "$geometry_patch" "$doc/geometry-v0.4.16.patch"
if [ "$#" -ge 7 ]; then
    install -m 644 "$processing_patch" "$doc/processing-v0.4.16.patch"
fi
if [ "$#" -ge 8 ]; then
    install -m 644 "$cancel_patch" "$doc/cancel-v0.4.16.patch"
fi
if [ "$#" -ge 9 ]; then
    install -m 644 "$status_patch" "$doc/status-v0.4.16.patch"
fi
if [ "$#" -ge 10 ]; then
    install -m 644 "$implicit_region_patch" "$doc/implicit-region-v0.4.16.patch"
fi
if [ "$#" -ge 11 ]; then
    install -m 644 "$exact_document_patch" "$doc/exact-document-v0.4.16.patch"
fi
if [ "$#" -ge 12 ]; then
    install -m 644 "$explicit_region_patch" "$doc/explicit-region-v0.4.16.patch"
fi
if [ "$#" -eq 13 ]; then
    install -m 644 "$tone_patch" "$doc/tone-v0.4.16.patch"
fi
install -m 644 "$0" "$doc/build_m1136_airsane_deb.sh"
tar -xOf "$upstream" "$archive_root/LICENSE" > "$doc/LICENSE"
cat > "$doc/copyright" <<'COPYRIGHT'
AirSane v0.4.16, commit e96627ae7a85e700fbb353b23deacfba868869ad.
Upstream source and copyright notices are in AirSane-v0.4.16.tar.gz.
Source: https://github.com/SimulPiscator/AirSane
The bundled changes are provided under the GNU General Public License version 3.
The full GNU General Public License version 3 is in LICENSE.
COPYRIGHT
cat > "$doc/README" <<'README'
To rebuild the daemon from the corresponding source:
  tar -xzf AirSane-v0.4.16.tar.gz
  cd SimulPiscator-AirSane-e96627a
  patch -p1 < ../lineart-v0.4.16.patch
  patch -p1 < ../geometry-v0.4.16.patch
  if [ -f ../processing-v0.4.16.patch ]; then
    patch -p1 < ../processing-v0.4.16.patch
  fi
  if [ -f ../cancel-v0.4.16.patch ]; then
    patch -p1 < ../cancel-v0.4.16.patch
  fi
  if [ -f ../status-v0.4.16.patch ]; then
    patch -p1 < ../status-v0.4.16.patch
  fi
  if [ -f ../implicit-region-v0.4.16.patch ]; then
    patch -p1 < ../implicit-region-v0.4.16.patch
  fi
  if [ -f ../exact-document-v0.4.16.patch ]; then
    patch -p1 < ../exact-document-v0.4.16.patch
  fi
  cmake -S . -B build -DCMAKE_BUILD_TYPE=MinSizeRel
  cmake --build build --parallel 1

Use the Pi's SANE, Avahi, libusb, JPEG and PNG development packages.
The resulting build/airsaned can be packaged with the supplied script and its SHA-256.
Set M1136_AIRSANE_STRICT_DOCUMENT=1 to opt in to exact platen reads and staged delivery.
The system AirSane executable and legacy service remain separate.
README

if [ "$#" -ge 12 ]; then
    sed -i '/^  cmake -S/i\  patch -p1 < ../explicit-region-v0.4.16.patch' "$doc/README"
fi
if [ "$#" -eq 13 ]; then
    sed -i '/^  cmake -S/i\  patch -p1 < ../tone-v0.4.16.patch' "$doc/README"
    sed -i '/^Use the Pi/a\Install libxml2-dev and its libicu-dev dependency for the tone patch.' "$doc/README"
fi

printf 'Source: %s\n\nPackage: %s\nArchitecture: armhf\n' "$package" "$package" > "$stage/debian/control"
dependencies=$(cd "$stage" && dpkg-shlibdeps -O -e"$executable")
case "$dependencies" in
    shlibs:Depends=*) dependencies=${dependencies#shlibs:Depends=} ;;
    *) exit 1 ;;
esac
test -n "$dependencies"
cat > "$payload/DEBIAN/control" <<CONTROL
Package: $package
Version: $version
Architecture: armhf
Section: utils
Priority: optional
Maintainer: M1136 Power Research
Depends: m1136-independent (>= $minimum_driver), $dependencies
Description: $description
 Installs a dedicated AirSane executable and its corresponding source.
CONTROL
(cd "$payload" && find usr -type f -print0 | sort -z | xargs -0 md5sum > DEBIAN/md5sums)
dpkg-deb --root-owner-group -Zgzip --uniform-compression --build "$payload" "$output"
