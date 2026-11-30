#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Add the job-retention source layer to the verified AirSane package layout.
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
    8bb816eb2685f39ecc10ed4703246fba9f8ba51c2f4234b65388f7a43eeaea33 job-retention-v0.4.16.patch | sha256sum -c -)
# The existing recipe enforces native ARMv6, validates the ELF and archive
# hashes, and discovers the executable's dependencies with dpkg-shlibdeps.
sh "$tool_dir/build_m1136_airsane_deb.sh" "$1" "$2" "$3" \
    "$patch_dir/lineart-v0.4.16.patch" "$patch_dir/geometry-v0.4.16.patch" "$stage/base.deb" \
    "$patch_dir/processing-v0.4.16.patch" "$patch_dir/cancel-v0.4.16.patch" \
    "$patch_dir/status-v0.4.16.patch" "$patch_dir/implicit-region-v0.4.16.patch" \
    "$patch_dir/exact-document-v0.4.16.patch" "$patch_dir/explicit-region-v0.4.16.patch" \
    "$patch_dir/tone-v0.4.16.patch"

dpkg-deb --raw-extract "$stage/base.deb" "$tree"
install -m 644 "$patch_dir/job-retention-v0.4.16.patch" "$doc/"
install -m 644 "$0" "$doc/build_m1136_airsane_lineart10_deb.sh"
sed -i -e 's/^Version: 0\.4\.16+lineart9$/Version: 0.4.16+lineart10/' \
    -e 's/^Description:.*/Description: AirSane with eSCL lineart, tone and active document job tracking/' "$tree/DEBIAN/control"
grep -qx 'Version: 0.4.16+lineart10' "$tree/DEBIAN/control"
sed -i '/^  cmake -S/i\  patch -p1 < ../job-retention-v0.4.16.patch' "$doc/README"
sed -i '/^The resulting build\/airsaned/c\Package build/airsaned using build_m1136_airsane_lineart10_deb.sh and its SHA-256.' "$doc/README"
cat >> "$doc/README" <<'README'

From the unpacked source directory, the lineart10 package can be rebuilt with:
  digest=$(sha256sum build/airsaned | cut -d ' ' -f 1)
  sh ../build_m1136_airsane_lineart10_deb.sh build/airsaned "$digest" ../AirSane-v0.4.16.tar.gz .. ../lineart10.deb
README
(cd "$tree" && find usr -type f -print0 | sort -z | xargs -0 md5sum > DEBIAN/md5sums)
dpkg-deb --root-owner-group -Zgzip --uniform-compression --build "$tree" "$output"
