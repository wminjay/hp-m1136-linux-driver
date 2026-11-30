#!/bin/sh
set -eu

repo=$(git rev-parse --show-toplevel)
lab="$repo/analysis/reimplementation/linux-print-layout"
revision=${M1136_LAYOUT_REVISION:-c37e30d43a9206a441cb8ac235bafaab30afeaae}
image=${M1136_LAYOUT_IMAGE:-m1136-ipp-envelope-env:local}
stage=$(mktemp -d)
trap 'rm -rf "$stage" "$stage.tar"' EXIT

mkdir "$stage/source"
git -C "$repo" archive "$revision" driver_reimplementation tools/print_jbig_decode_reference.c > "$stage/source.tar"
tar -xf "$stage/source.tar" -C "$stage/source"
rm "$stage/source.tar"
cp "$repo/analysis/reference-source/jbigkit-2.2/jbigkit-2.2.tar.gz" "$stage/source/"
cp "$lab/lab.sh" "$lab/verify.py" "$stage/"
git -C "$repo" rev-parse "$revision^{commit}"
limactl shell default -- nerdctl image inspect "$image" --format '{{.Id}} {{.Architecture}}'

# The container has neither an external network nor a real print backend.
COPYFILE_DISABLE=1 tar --format=ustar -cf "$stage.tar" -C "$stage" .
limactl shell default -- nerdctl run --rm --network none -i \
    -e M1136_ISOLATED_AUDIT=1 "$image" sh -ec '
        mkdir -p /tmp/m1136-layout
        cd /tmp/m1136-layout
        tar -xf -
        exec sh lab.sh "$@"
    ' sh "$@" < "$stage.tar"
