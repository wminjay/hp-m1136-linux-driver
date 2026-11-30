#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Package the opt-in fixed Gray8 ticket bridge on the lineart10 layout.
set -eu
export LC_ALL=C
umask 022

if [ "$#" -ne 5 ]; then
    printf 'Usage: %s BINARY BINARY_SHA256 UPSTREAM_ARCHIVE PATCH_DIR OUTPUT_DEB\n' "$0" >&2
    exit 2
fi
test ! -e "$5" && test ! -L "$5"
patch_dir=$(realpath -e -- "$4")
output=$(realpath -m -- "$5")
tool_dir=$(dirname -- "$(realpath -e -- "$0")")
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
tree="$stage/package"
doc="$tree/usr/share/doc/m1136-independent-airsane-lineart"

(cd "$patch_dir" && printf '%s  %s\n' \
    4e72d141611a81fdaa446e77a4643fde139db188e0f1d0a996810b2582053953 fixed-gray-1200-v0.4.16.patch | sha256sum -c -)
sh "$tool_dir/build_m1136_airsane_lineart10_deb.sh" "$1" "$2" "$3" "$patch_dir" "$stage/base.deb"

dpkg-deb --raw-extract "$stage/base.deb" "$tree"
install -m 644 "$patch_dir/fixed-gray-1200-v0.4.16.patch" "$doc/"
install -m 644 "$0" "$doc/build_m1136_airsane_lineart11_deb.sh"
sed -i -e 's/^Version: 0\.4\.16+lineart10$/Version: 0.4.16+lineart11/' \
    -e 's/^Description:.*/Description: AirSane with eSCL lineart, tone, job tracking and an opt-in fixed Gray8 1200 dpi ticket/' "$tree/DEBIAN/control"
grep -qx 'Version: 0.4.16+lineart11' "$tree/DEBIAN/control"
sed -i '/^  cmake -S/i\  patch -p1 < ../fixed-gray-1200-v0.4.16.patch' "$doc/README"
sed -i '/^Package build\/airsaned using/,$d' "$doc/README"
cat >> "$doc/README" <<'README'
From the unpacked source directory, the lineart11 package can be rebuilt with:
  digest=$(sha256sum build/airsaned | cut -d ' ' -f 1)
  sh ../build_m1136_airsane_lineart11_deb.sh build/airsaned "$digest" ../AirSane-v0.4.16.tar.gz .. ../lineart11.deb

The private fixed Gray8 1200 dpi ticket is disabled by default. It requires
M1136_AIRSANE_FIXED_GRAY_1200=1 and M1136_AIRSANE_STRICT_DOCUMENT=1 in the
daemon environment, plus the independent SANE backend built with the fixed
gray-1200-roi preset. Ordinary eSCL capability discovery is unchanged.
README
(cd "$tree" && find usr -type f -print0 | sort -z | xargs -0 md5sum > DEBIAN/md5sums)
dpkg-deb --root-owner-group -Zgzip --uniform-compression --build "$tree" "$output"
