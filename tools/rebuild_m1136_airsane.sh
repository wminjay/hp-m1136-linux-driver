#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Rebuild AirSane from the pinned archive and patch stack.
set -eu

lineart10=false
lineart11=false
lineart12=false
lineart13=false
if [ "${1:-}" = --lineart13 ]; then
    lineart10=true
    lineart11=true
    lineart12=true
    lineart13=true
    shift
elif [ "${1:-}" = --lineart12 ]; then
    lineart10=true
    lineart11=true
    lineart12=true
    shift
elif [ "${1:-}" = --lineart11 ]; then
    lineart10=true
    lineart11=true
    shift
elif [ "${1:-}" = --lineart10 ]; then
    lineart10=true
    shift
fi
if [ "$#" -lt 3 ]; then
    printf 'Usage: %s [--lineart10|--lineart11|--lineart12|--lineart13] --binary|--deb UPSTREAM_ARCHIVE OUTPUT [CMAKE_OPTION ...]\n' "$0" >&2
    exit 2
fi
mode=$1
case "$mode" in
    --binary) ;;
    --deb)
        if [ "$lineart13" = true ]; then
            printf 'lineart13 is an isolated binary-only fixture.\n' >&2
            exit 2
        fi
        if [ "$lineart12" = true ]; then
            printf 'lineart12 is an isolated binary-only fixture.\n' >&2
            exit 2
        fi
        if [ "$(dpkg --print-architecture)" != armhf ] || [ "$(uname -m)" != armv6l ]; then
            printf 'Debian package output requires a native ARMv6 armhf host.\n' >&2
            exit 2
        fi
        ;;
    *) exit 2 ;;
esac
archive=$(realpath -e -- "$2")
output_dir=$(realpath -e -- "$(dirname -- "$3")")
output="$output_dir/$(basename -- "$3")"
shift 3
if [ -e "$output" ] || [ -L "$output" ]; then
    printf 'Output already exists: %s\n' "$output" >&2
    exit 2
fi

export LC_ALL=C TZ=UTC
# The UTC timestamp of the root entry in the pinned upstream archive.
export SOURCE_DATE_EPOCH=1793620743
export DPKG_DEB_COMPRESSOR_LEVEL=9
umask 022
tool_dir=$(dirname -- "$(realpath -e -- "$0")")
patch_dir="$tool_dir/../analysis/reimplementation/linux-airsane-service"
printf '0cc662c39978daefa8cfcaa6627054afcb17de166614a0119be4230ad10f1f86  %s\n' "$archive" | sha256sum -c -
(cd "$patch_dir" && sha256sum -c - <<'CHECKSUMS'
74c6ee55df01f425edd985dd19a112fc8b1eb7926803e56e6b24c078d3136645  lineart-v0.4.16.patch
ce958c0ad5b43b4cb4d371bfbec627b1e619ce9a6dcb159a138495ca79342c88  geometry-v0.4.16.patch
4260a604a17f5f476623fc19845c9b3828e5e34b311fd697c02e8b6d18ddf8e0  processing-v0.4.16.patch
4bb12ccfdc0e7dabba91f680d75b23ab1fa14dd218f2ab68d43a15538e3796c3  cancel-v0.4.16.patch
c1e0df579045a43a4f92274030e7820ddd3d5c98a8d8d358448d73a5dbd1c445  status-v0.4.16.patch
5663dcdfe986761dfb21dc5ed99ebcd4501293196d28d717d5829f4db274c251  implicit-region-v0.4.16.patch
f1ec9546626c19594639b8667e02dcd66fc35eb4606990ff0d4e6244834c79b8  exact-document-v0.4.16.patch
753e1964946e646b572a3a8c392a430e131cf791f816eb15bef2e8ad816ce352  explicit-region-v0.4.16.patch
23b8ab6bbb2be1684d3eee2b7a697b7535d7ef4d0bbaf942c7fefc1e53e24c3a  tone-v0.4.16.patch
CHECKSUMS
)

work=$(mktemp -d "${TMPDIR:-/tmp}/m1136-airsane.XXXXXX")
publish=
cleanup() {
    rm -rf -- "$work"
    if [ -n "$publish" ]; then
        rm -rf -- "$publish"
    fi
}
trap cleanup EXIT
work=$(realpath -e -- "$work")
source_dir="$work/SimulPiscator-AirSane-e96627a"
build_dir="$work/build"
tar -xzf "$archive" -C "$work"
for name in lineart geometry processing cancel status implicit-region exact-document explicit-region tone; do
    patch --batch --forward --fuzz=0 -d "$source_dir" -p1 < "$patch_dir/$name-v0.4.16.patch"
done
if [ "$lineart10" = true ]; then
    (cd "$patch_dir" && printf '%s  %s\n' \
        8bb816eb2685f39ecc10ed4703246fba9f8ba51c2f4234b65388f7a43eeaea33 job-retention-v0.4.16.patch | sha256sum -c -)
    patch --batch --forward --fuzz=0 -d "$source_dir" -p1 < "$patch_dir/job-retention-v0.4.16.patch"
fi
if [ "$lineart11" = true ]; then
    (cd "$patch_dir" && printf '%s  %s\n' \
        4e72d141611a81fdaa446e77a4643fde139db188e0f1d0a996810b2582053953 fixed-gray-1200-v0.4.16.patch | sha256sum -c -)
    patch --batch --forward --fuzz=0 -d "$source_dir" -p1 < "$patch_dir/fixed-gray-1200-v0.4.16.patch"
fi
if [ "$lineart12" = true ]; then
    (cd "$patch_dir" && printf '%s  %s\n' \
        4ab1350aa9dd06bb1695beb097fa200556cf3b98e86ab342f3e5f2c022041ee7 gray-1200-right-strip-v0.4.16.patch | sha256sum -c -)
    patch --batch --forward --fuzz=0 -d "$source_dir" -p1 < "$patch_dir/gray-1200-right-strip-v0.4.16.patch"
fi

if [ "$lineart13" = true ]; then
    (cd "$patch_dir" && printf '%s  %s\n' \
        a2457fd234aec78d388bffbe9df85dd1413654532887aabec01f74a1579dd794 rgb-1200-bottom-strip-v0.4.16.patch | sha256sum -c -)
    patch --batch --forward --fuzz=0 -d "$source_dir" -p1 < "$patch_dir/rgb-1200-bottom-strip-v0.4.16.patch"
fi

# Upstream's version.cmake probes Git. The pinned archive is a release
# snapshot, even when the scratch directory sits inside another checkout.
unset GIT_DIR GIT_WORK_TREE GIT_COMMON_DIR
export GIT_CEILING_DIRECTORIES="$work"
export GIT_DISCOVERY_ACROSS_FILESYSTEM=0
export M1136_AIRSANE_BUILD_ROOT="$work"
launcher="$work/prefix-map"
cat > "$launcher" <<'LAUNCHER'
#!/bin/sh
compiler=$1
shift
exec "$compiler" "-ffile-prefix-map=$M1136_AIRSANE_BUILD_ROOT=/usr/src/m1136-airsane" "$@"
LAUNCHER
chmod 755 "$launcher"

cmake -S "$source_dir" -B "$build_dir" "$@" \
    -DCMAKE_BUILD_TYPE=MinSizeRel -DCMAKE_SKIP_RPATH=ON \
    "-DCMAKE_C_COMPILER_LAUNCHER=$launcher" "-DCMAKE_CXX_COMPILER_LAUNCHER=$launcher"
cmake --build "$build_dir" --parallel "${CMAKE_BUILD_PARALLEL_LEVEL:-1}"
binary="$build_dir/airsaned"
digest=$(sha256sum "$binary" | cut -d ' ' -f 1)
printf 'AirSane ELF SHA-256 %s\n' "$digest"

publish=$(mktemp -d -- "$output_dir/.m1136-airsane-output.XXXXXX")
if [ "$mode" = --deb ] && [ "$lineart11" = true ]; then
    artifact="$publish/airsane.deb"
    sh "$tool_dir/build_m1136_airsane_lineart11_deb.sh" "$binary" "$digest" "$archive" "$patch_dir" "$artifact"
elif [ "$mode" = --deb ] && [ "$lineart10" = true ]; then
    artifact="$publish/airsane.deb"
    sh "$tool_dir/build_m1136_airsane_lineart10_deb.sh" "$binary" "$digest" "$archive" "$patch_dir" "$artifact"
elif [ "$mode" = --deb ]; then
    sh "$tool_dir/build_m1136_airsane_deb.sh" "$binary" "$digest" "$archive" \
        "$patch_dir/lineart-v0.4.16.patch" "$patch_dir/geometry-v0.4.16.patch" "$publish/airsane.deb" \
        "$patch_dir/processing-v0.4.16.patch" "$patch_dir/cancel-v0.4.16.patch" \
        "$patch_dir/status-v0.4.16.patch" "$patch_dir/implicit-region-v0.4.16.patch" \
        "$patch_dir/exact-document-v0.4.16.patch" "$patch_dir/explicit-region-v0.4.16.patch" \
        "$patch_dir/tone-v0.4.16.patch"
    artifact="$publish/airsane.deb"
else
    artifact="$publish/airsaned"
    install -m 755 "$binary" "$artifact"
fi
ln -T -- "$artifact" "$output"
sha256sum "$output"
