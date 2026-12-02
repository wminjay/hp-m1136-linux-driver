#!/bin/sh
set -eu

repo=$(git rev-parse --show-toplevel)
lab="$repo/analysis/reimplementation/linux-print-layout"
revision=${M1136_LAYOUT_REVISION:-c37e30d43a9206a441cb8ac235bafaab30afeaae}
image=${M1136_LAYOUT_IMAGE:-m1136-ipp-envelope-env:local}
native_ranges=${M1136_LAYOUT_NATIVE_RANGES:-0}
pdf_stdin=${M1136_LAYOUT_PDF_STDIN:-0}
orientation_audit=0
quality_audit=0
nup_ranges=0
multidoc=0
multidoc_backend=0
multidoc_formats=0
multidoc_empty=0
partial_document=0
gzip_wire=0
gzip_formats=0
cancel_waiting_backend=0
case "${1:-}" in
--multi-document-backend|--multi-document-formats|--multi-document-empty|--single-document-partial|--gzip-wire|--gzip-formats|--cancel-waiting-backend)
    multidoc_backend=1
    if [ "$1" = --multi-document-formats ]; then
        multidoc_formats=1
    elif [ "$1" = --multi-document-empty ]; then
        multidoc_empty=1
    elif [ "$1" = --single-document-partial ]; then
        partial_document=1
    elif [ "$1" = --gzip-wire ]; then
        gzip_wire=1
    elif [ "$1" = --gzip-formats ]; then
        gzip_formats=1
    elif [ "$1" = --cancel-waiting-backend ]; then
        cancel_waiting_backend=1
    fi
    native_ranges=1
    revision=${M1136_LAYOUT_REVISION:-HEAD}
    shift
    if [ "$#" -ne 0 ] || [ "$pdf_stdin" = 1 ]; then
        echo 'The private backend test requires the normal scheduler filter chain.' >&2
        exit 2
    fi
    ;;
esac
if [ "${1:-}" = --multi-document ]; then
    multidoc=1
    native_ranges=1
    shift
    if [ "$#" -ne 0 ] || [ "$pdf_stdin" = 1 ]; then
        echo 'The multi-document audit requires the normal scheduler filter chain.' >&2
        exit 2
    fi
fi
if [ "${1:-}" = --nup-ranges ]; then
    nup_ranges=1
    native_ranges=1
    shift
    if [ "$#" -ne 0 ]; then
        echo 'The N-up range audit takes no extra arguments.' >&2
        exit 2
    fi
fi
if [ "${1:-}" = --orientation-audit ]; then
    orientation_audit=1
    shift
    if [ "$native_ranges" = 1 ] || [ "$#" -ne 0 ]; then
        echo 'The orientation audit uses the stock PDF filter and takes no extra arguments.' >&2
        exit 2
    fi
fi
if [ "${1:-}" = --print-quality ]; then
    quality_audit=1
    native_ranges=1
    shift
    if [ "$pdf_stdin" = 1 ] || [ "$#" -ne 0 ]; then
        echo 'The print quality audit uses the normal scheduler filter chain and takes no extra arguments.' >&2
        exit 2
    fi
fi
if [ "$native_ranges" = 1 ]; then
    image=${M1136_LAYOUT_IMAGE:-m1136-ipp-layout-native-env:local}
fi
stage=$(mktemp -d)
trap 'rm -rf "$stage" "$stage.tar"' EXIT

mkdir "$stage/source"
git -C "$repo" archive "$revision" driver_reimplementation tools/print_jbig_decode_reference.c > "$stage/source.tar"
tar -xf "$stage/source.tar" -C "$stage/source"
rm "$stage/source.tar"
cp "$repo/analysis/reference-source/jbigkit-2.2/jbigkit-2.2.tar.gz" "$stage/source/"
cp "$lab/lab.sh" "$lab/verify.py" "$stage/"
if [ "$orientation_audit" = 1 ]; then
    cp "$lab/verify_orientation.py" "$stage/"
fi
if [ "$nup_ranges" = 1 ]; then
    cp "$lab/verify_nup_ranges.py" "$stage/"
fi
if [ "$multidoc" = 1 ] || [ "$multidoc_backend" = 1 ]; then
    cp "$lab/verify.py" "$stage/layout.py"
    cp "$lab/verify_multidoc.py" "$stage/"
fi
if [ "$multidoc_backend" = 1 ]; then
    cp "$lab/multidoc_fake_usb.py" "$lab/verify_multidoc_backend.py" "$lab/raw_ipp.py" "$stage/"
    if git -C "$repo" cat-file -e "$revision:tools/m1136_gstoraster.py" 2>/dev/null; then
        git -C "$repo" show "$revision:tools/m1136_gstoraster.py" > "$stage/gstoraster.py"
    fi
    if git -C "$repo" cat-file -e "$revision:tools/m1136_gziptoany.py" 2>/dev/null; then
        git -C "$repo" show "$revision:tools/m1136_gziptoany.py" > "$stage/gziptoany.py"
    fi
fi
if [ "$multidoc_formats" = 1 ]; then
    cp "$lab/verify_multidoc_formats.py" "$stage/"
fi
if [ "$multidoc_empty" = 1 ]; then
    cp "$lab/verify_multidoc_empty.py" "$stage/"
fi
if [ "$partial_document" = 1 ]; then
    cp "$lab/verify_partial_document.py" "$lab/make_quality_raster.c" "$stage/"
fi
if [ "$gzip_wire" = 1 ]; then
    cp "$lab/verify_gzip_wire.py" "$stage/"
fi
if [ "$gzip_formats" = 1 ]; then
    cp "$lab/verify_gzip_formats.py" "$lab/verify_multidoc_formats.py" "$stage/"
fi
if [ "$native_ranges" = 1 ] && [ "$multidoc_backend" != 1 ]; then
    cp "$repo/driver_reimplementation/native/print_pdf_ranges.cc" "$stage/source/driver_reimplementation/native/"
fi
if [ "$quality_audit" = 1 ]; then
    native="$repo/driver_reimplementation/native"
    staged_native="$stage/source/driver_reimplementation/native"
    cp "$staged_native/m1136-cups.ppd" "$stage/quality-baseline.ppd"
    cp "$native/m1136-cups.ppd" "$native/print_raster_preflight.c" "$staged_native/"
    cp "$lab/verify_quality.py" "$lab/make_quality_raster.c" "$stage/"
    cp "$repo/tools/m1136_cups_prepare.sh" "$repo/tools/m1136_network.py" "$stage/"
fi
git -C "$repo" rev-parse "$revision^{commit}"
limactl shell default -- nerdctl image inspect "$image" --format '{{.Id}} {{.Architecture}}'

# The container has neither an external network nor a real print backend.
COPYFILE_DISABLE=1 tar --format=ustar -cf "$stage.tar" -C "$stage" .
limactl shell default -- nerdctl run --rm --pull=never --network none -i \
    -e M1136_ISOLATED_AUDIT=1 -e M1136_LAYOUT_NATIVE_RANGES="$native_ranges" \
    -e M1136_LAYOUT_ORIENTATION_AUDIT="$orientation_audit" \
    -e M1136_LAYOUT_QUALITY_AUDIT="$quality_audit" \
    -e M1136_LAYOUT_NUP_RANGES="$nup_ranges" \
    -e M1136_LAYOUT_MULTIDOC="$multidoc" \
    -e M1136_LAYOUT_MULTIDOC_BACKEND="$multidoc_backend" \
    -e M1136_LAYOUT_MULTIDOC_FORMATS="$multidoc_formats" \
    -e M1136_LAYOUT_MULTIDOC_EMPTY="$multidoc_empty" \
    -e M1136_LAYOUT_PARTIAL_DOCUMENT="$partial_document" \
    -e M1136_LAYOUT_GZIP_WIRE="$gzip_wire" \
    -e M1136_LAYOUT_GZIP_FORMATS="$gzip_formats" \
    -e M1136_LAYOUT_CANCEL_WAITING_BACKEND="$cancel_waiting_backend" \
    -e M1136_LAYOUT_EXPECT_PARTIAL="${M1136_LAYOUT_EXPECT_PARTIAL:-0}" \
    -e M1136_LAYOUT_RENDERER_CPU_LIMIT="${M1136_LAYOUT_RENDERER_CPU_LIMIT:-1}" \
    -e M1136_MULTIDOC_SETTLE_SECONDS="${M1136_MULTIDOC_SETTLE_SECONDS:-30}" \
    -e M1136_LAYOUT_PDF_STDIN="$pdf_stdin" "$image" sh -ec '
        mkdir -p /tmp/m1136-layout
        cd /tmp/m1136-layout
        tar -xf -
        exec sh lab.sh "$@"
    ' sh "$@" < "$stage.tar"
