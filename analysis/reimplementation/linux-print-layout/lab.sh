#!/bin/sh
set -eu
test "${M1136_ISOLATED_AUDIT:-}" = 1
export LC_ALL=C
dpkg-query -W cups cups-filters ghostscript
root=/tmp/m1136-layout
chmod 755 "$root"
src=$root/source/driver_reimplementation/native
for d in config cache spool state temp capture serverbin serverbin/filter serverbin/backend source; do
    mkdir -p "$root/$d"
done
chown lp:lp "$root/temp" "$root/capture"
package=${M1136_LAYOUT_PACKAGE_ROOT:-}
model="$src/m1136-cups.ppd"
if [ -n "$package" ]; then
    install -m 755 "$package/usr/lib/cups/filter/rastertom1136" "$root/real-filter"
    model="$package/usr/share/ppd/m1136-independent/m1136.ppd"
    sha256sum "$root/real-filter" "$model"
else
    cc -std=c11 -O2 -Wall -Wextra -Werror "$src/print_cups_filter.c" "$src/print_job.c" -lcups -o "$root/real-filter"
fi
ln -s /usr/lib/cups/daemon "$root/serverbin/daemon"
for f in gstoraster gziptoany imagetopdf texttopdf pdftops pstops; do
    if [ -x "/usr/lib/cups/filter/$f" ]; then
        ln -s "/usr/lib/cups/filter/$f" "$root/serverbin/filter/$f"
    fi
done
if [ "${M1136_LAYOUT_QUALITY_AUDIT:-0}" = 1 ] || [ "${M1136_LAYOUT_PARTIAL_DOCUMENT:-0}" = 1 ]; then
    cups_headers=${M1136_LAYOUT_CUPS_INCLUDE:-/usr/include}
    if [ -n "$package" ] && [ -x "$package/usr/lib/m1136-independent/cups/filter/rastertopdf" ]; then
        install -m 755 "$package/usr/lib/m1136-independent/cups/filter/rastertopdf" "$root/serverbin/filter/rastertopdf"
    else
        cc -std=c11 -O2 -Wall -Wextra -Werror -isystem "$cups_headers" "$src/print_raster_preflight.c" -l:libcups.so.2 \
            -o "$root/serverbin/filter/rastertopdf"
    fi
    cc -std=c11 -O2 -Wall -Wextra -Werror -isystem "$cups_headers" "$root/make_quality_raster.c" -l:libcups.so.2 \
        -o "$root/make-quality-raster"
fi
if [ -n "$package" ] && [ "$M1136_LAYOUT_NATIVE_RANGES" = 1 ]; then
    target="$package/usr/lib/m1136-independent/cups/filter/pdftopdf"
    sha256sum "$target"
    # CUPS requires the executable selected as a filter to be owned by root.
    install -m 755 "$target" "$root/serverbin/filter/pdftopdf"
elif [ "$M1136_LAYOUT_NATIVE_RANGES" = 1 ]; then
    sha256sum "$src/print_pdf_ranges.cc"
    qpdf --version
    c++ -std=c++17 -Wall -Wextra -Werror -O2 -DPOINTERHOLDER_TRANSITION=4 \
        "$src/print_pdf_ranges.cc" -Wl,-z,relro,-z,now -l:libcups.so.2 -l:libqpdf.so.29 \
        -o "$root/serverbin/filter/pdftopdf"
elif [ "${M1136_LAYOUT_ORIENTATION_AUDIT:-0}" = 1 ]; then
    cat > "$root/serverbin/filter/pdftopdf" <<'END'
#!/bin/sh
set -eu
{
    printf 'job-opts=%s\n' "$5"
    printf 'CONTENT_TYPE=%s\n' "${CONTENT_TYPE:-}"
    printf 'FINAL_CONTENT_TYPE=%s\n' "${FINAL_CONTENT_TYPE:-}"
    printf 'CUPS_FILETYPE=%s\n' "${CUPS_FILETYPE:-}"
    printf 'PPD=%s\n' "${PPD:-}"
} > "/tmp/m1136-layout/capture/$1.pdf-options"
exec /usr/lib/cups/filter/pdftopdf "$@"
END
    chmod 755 "$root/serverbin/filter/pdftopdf"
else
    ln -s /usr/lib/cups/filter/pdftopdf "$root/serverbin/filter/pdftopdf"
fi
cat > "$root/serverbin/filter/rastertom1136" <<'END'
#!/bin/bash
set -euo pipefail
base=/tmp/m1136-layout
[ ! -e "$base/isolated-fake-usb" ] || export M1136_RENDER_TOKEN_FILE="$base/render-token"
printf '%s\n' "$5" > "$base/capture/$1.options"
if [ "$#" -eq 6 ]; then
    tee "$base/capture/$1.ras" < "$6" | "$base/real-filter" "$1" "$2" "$3" "$4" "$5" || exit $?
else
    tee "$base/capture/$1.ras" | "$base/real-filter" "$@" || exit $?
fi
if [ "$3" = cancel-waiting-backend ] && [ -f "$base/isolated-fake-usb" ] && [ -f "$base/cancel-test-enabled" ]; then
    # Test fixture only: keep the producer end open after the final bytes even
    # when cupsd asks all filters to stop. The test releases it explicitly.
    trap '' TERM
    pipe=$(readlink "/proc/$$/fd/1") || exit 1
    printf '%s %s\n' "$$" "$pipe" > "$base/capture/$1.producer-open"
    for i in $(seq 1 300); do
        [ ! -f "$base/capture/$1.producer-release" ] || exit 0
        if [ -f "$base/capture/$1.producer-probe" ] && [ ! -e "$base/capture/$1.producer-probed" ]; then
            pipe=$(readlink "/proc/$$/fd/1") || exit 1
            printf '%s %s\n' "$$" "$pipe" > "$base/capture/$1.producer-probed"
        fi
        sleep .1
    done
    exit 1
fi
END
cat > "$root/serverbin/backend/m1136capture" <<'END'
#!/bin/sh
if [ "$#" -eq 0 ]; then
    printf 'direct m1136capture:/printer "M1136 local test" "M1136 file capture"\n'
elif [ "$#" -eq 6 ]; then
    cat "$6" > "/tmp/m1136-layout/capture/$1.zjs"
else
    cat > "/tmp/m1136-layout/capture/$1.zjs"
fi
if [ "$#" -gt 0 ] && [ -x /tmp/m1136-layout/multidoc-backend ]; then
    exec /tmp/m1136-layout/multidoc-backend "$1"
fi
END
chmod 755 "$root/serverbin/backend/m1136capture" "$root/serverbin/filter/rastertom1136"
uri=m1136capture:/printer
render_environment=
if [ "${M1136_LAYOUT_MULTIDOC_BACKEND:-0}" = 1 ]; then
    test ! -e /dev/bus/usb
    chown root:root "$root"
    touch "$root/isolated-fake-usb"
    if [ "${M1136_LAYOUT_CANCEL_WAITING_BACKEND:-0}" = 1 ]; then
        touch "$root/cancel-test-enabled"
    fi
    mkdir -m 700 "$root/backend-state"
    chown lp:lp "$root/backend-state"
    mkdir -m 755 "$root/lease"
    install -o root -g lp -m 660 /dev/null "$root/lease/device.lock"
    head -c 32 /dev/urandom > "$root/render-token"
    chown root:lp "$root/render-token"
    chmod 640 "$root/render-token"
    render_environment="SetEnv M1136_RENDER_TOKEN_FILE $root/render-token"
    gzip_filter=$root/gziptoany.py
    if [ -n "$package" ] && [ -x "$package/usr/lib/m1136-independent/cups/filter/gziptoany" ]; then
        gzip_filter="$package/usr/lib/m1136-independent/cups/filter/gziptoany"
    fi
    if [ -f "$gzip_filter" ]; then
        unlink "$root/serverbin/filter/gziptoany"
        install -m 755 "$gzip_filter" "$root/serverbin/filter/gziptoany"
    fi
    renderer=/usr/lib/cups/filter/gstoraster
    if [ "${M1136_LAYOUT_PARTIAL_DOCUMENT:-0}" = 1 ]; then
        cat > "$root/limited-gstoraster" <<'END'
#!/bin/sh
if [ "$3" = renderer-interrupted ]; then
    read -r seconds < /tmp/m1136-layout/renderer-cpu-limit
    exec /usr/bin/prlimit --cpu="$seconds:$seconds" /usr/lib/cups/filter/gstoraster "$@"
fi
exec /usr/lib/cups/filter/gstoraster "$@"
END
        chmod 755 "$root/limited-gstoraster"
        printf '%s\n' "${M1136_LAYOUT_RENDERER_CPU_LIMIT:-1}" > "$root/renderer-cpu-limit"
        renderer=$root/limited-gstoraster
    fi
    renderer_wrapper=$root/gstoraster.py
    if [ -n "$package" ] && [ -x "$package/usr/lib/m1136-independent/cups/filter/gstoraster" ]; then
        renderer_wrapper="$package/usr/lib/m1136-independent/cups/filter/gstoraster"
    fi
    if [ -f "$renderer_wrapper" ]; then
        filter=$root/usr/lib/m1136-independent/cups/filter/gstoraster
        mkdir -p "${filter%/*}" "$root/run/m1136-independent-cups"
        ln "$root/render-token" "$root/run/m1136-independent-cups/render-token"
        if [ "$renderer" = /usr/lib/cups/filter/gstoraster ]; then
            install -m 755 "$renderer_wrapper" "$filter"
        else
            sed "s|/usr/lib/cups/filter/gstoraster|$renderer|" "$renderer_wrapper" > "$filter"
            chmod 755 "$filter"
        fi
        renderer=$filter
    fi
    unlink "$root/serverbin/filter/gstoraster"
    ln -s "$renderer" "$root/serverbin/filter/gstoraster"
    cat > "$root/serverbin/backend/m1136usb" <<'END'
#!/bin/sh
set -eu
base=/tmp/m1136-layout
export PYTHONPATH="$base/source"
exec /usr/bin/python3 "$base/multidoc_fake_usb.py" "$@"
END
    chmod 755 "$root/serverbin/backend/m1136usb"
    uri=m1136usb:/printer
fi
if [ "${M1136_LAYOUT_MULTIDOC:-0}" = 1 ]; then
    cat > "$root/multidoc-backend" <<'END'
#!/bin/sh
set -eu
base=/tmp/m1136-layout/capture/$1
cat > "$base.active.test" <<TEST
{
OPERATION Get-Job-Attributes
GROUP operation-attributes-tag
ATTR charset attributes-charset utf-8
ATTR language attributes-natural-language en
ATTR uri printer-uri \$uri
ATTR integer job-id $1
ATTR keyword requested-attributes job-state,number-of-documents
STATUS successful-ok
}
TEST
ipptool -tv ipp://127.0.0.1:8631/printers/M1136 "$base.active.test" > "$base.active.ipp"
END
    chmod 755 "$root/multidoc-backend"
fi
cat > "$root/cups-files.conf" <<END
AccessLog stderr
ErrorLog stderr
PageLog stderr
CacheDir $root/cache
RequestRoot $root/spool
StateDir $root/state
TempDir $root/temp
ServerRoot $root/config
ServerBin $root/serverbin
$render_environment
DataDir /usr/share/cups
Printcap $root/printcap
CreateSelfSignedCerts No
FileDevice No
END
tcp_listen=
if [ "${M1136_LAYOUT_QUALITY_AUDIT:-0}" != 1 ]; then
    tcp_listen='Listen 127.0.0.1:8631'
fi
cat > "$root/cupsd.conf" <<END
$tcp_listen
Listen $root/cups.sock
Browsing Off
WebInterface No
LogLevel debug2
PreserveJobHistory Yes
PreserveJobFiles No
<Location />
  Order deny,allow
  Allow localhost
</Location>
<Location /admin>
  Order deny,allow
  Allow localhost
</Location>
END
/usr/sbin/cupsd -t -c "$root/cupsd.conf" -s "$root/cups-files.conf" > "$root/config.log" 2>&1
/usr/sbin/cupsd -f -c "$root/cupsd.conf" -s "$root/cups-files.conf" > "$root/scheduler.log" 2>&1 &
pid=$!
trap 'kill "$pid" >/dev/null 2>&1 || :; wait "$pid" || :' EXIT
for tick in 1 2 3 4 5; do [ ! -S "$root/cups.sock" ] || break; sleep 1; done
if [ "${M1136_LAYOUT_MULTIDOC_BACKEND:-0}" = 1 ]; then
    stat -c '%A %a %u:%g %n' "$root" "$root/cups.sock"
fi
export CUPS_SERVER="$root/cups.sock"
if [ "$M1136_LAYOUT_PDF_STDIN" = 1 ]; then
    # Forward PDF unchanged to exercise the scheduler pipe instead of argv[6].
    cat > "$root/serverbin/filter/layout-pdf-pipe" <<'END'
#!/bin/sh
if [ "$#" -eq 6 ]; then
    exec cat -- "$6"
fi
exec cat
END
    chmod 755 "$root/serverbin/filter/layout-pdf-pipe"
    cp "$model" "$root/pipe.ppd"
    model="$root/pipe.ppd"
    printf '\n*cupsPreFilter: "application/pdf 0 layout-pdf-pipe"\n' >> "$model"
fi
lpadmin -p M1136 -E -v "$uri" -P "$model" -o printer-is-shared=true -o printer-error-policy=abort-job
if [ "${M1136_LAYOUT_QUALITY_AUDIT:-0}" = 1 ]; then
    cupstestppd -I filters "$model"
    lpadmin -p Baseline -E -v m1136capture:/printer -P "$root/quality-baseline.ppd" \
        -o printer-is-shared=true -o printer-error-policy=abort-job
    prefix=$root/migration
    runtime=$prefix/usr/lib/m1136-independent
    templates=$prefix/usr/share/ppd/m1136-independent
    state=$root/migration-state
    installed=$state/config/ppd/M1136Independent.ppd
    mkdir -p "$runtime/cups/backend" "$templates"
    ln -s "$root/serverbin/backend/m1136capture" "$runtime/cups/backend/m1136usb"
    install -m 755 "$root/m1136_cups_prepare.sh" "$runtime/cups-prepare"
    install -m 755 "$root/m1136_network.py" "$runtime/m1136-network"
    install -m 644 "$root/quality-baseline.ppd" "$templates/m1136.ppd"
    "$runtime/cups-prepare" "$state" "$root/migration-run"
    cmp "$installed" "$root/quality-baseline.ppd"
    install -m 644 "$model" "$templates/m1136.ppd"
    "$runtime/cups-prepare" "$state" "$root/migration-run"
    cmp "$installed" "$model"
    sed 's/DefaultEconoMode: Off/DefaultEconoMode: On/' "$root/quality-baseline.ppd" > "$root/quality-custom.ppd"
    cp "$root/quality-custom.ppd" "$installed"
    "$runtime/cups-prepare" "$state" "$root/migration-run"
    cmp "$installed" "$root/quality-custom.ppd"
    echo "Queue preparation upgraded the stock PPD and preserved a customized PPD."
fi
cd "$root"
archive=source/jbigkit-2.2.tar.gz
printf '%s  %s\n' 3302109c93b7befbffa3cfe8bceb4355f19dea0ee7dcb5f33710b1648bf6645c "$archive" | sha256sum -c
tar -xzf "$archive" -C source
ref=source/jbigkit-2.2/libjbig
cc -std=c11 -O2 -I"$ref" source/tools/print_jbig_decode_reference.c "$ref/jbig.c" "$ref/jbig_ar.c" -o decode-jbig
probe=verify.py
if [ "${M1136_LAYOUT_ORIENTATION_AUDIT:-0}" = 1 ]; then
    probe=verify_orientation.py
elif [ "${M1136_LAYOUT_QUALITY_AUDIT:-0}" = 1 ]; then
    probe=verify_quality.py
elif [ "${M1136_LAYOUT_NUP_RANGES:-0}" = 1 ]; then
    probe=verify_nup_ranges.py
elif [ "${M1136_LAYOUT_MULTIDOC:-0}" = 1 ]; then
    probe=verify_multidoc.py
elif [ "${M1136_LAYOUT_MULTIDOC_FORMATS:-0}" = 1 ]; then
    probe=verify_multidoc_formats.py
elif [ "${M1136_LAYOUT_MULTIDOC_EMPTY:-0}" = 1 ]; then
    probe=verify_multidoc_empty.py
elif [ "${M1136_LAYOUT_PARTIAL_DOCUMENT:-0}" = 1 ]; then
    probe=verify_partial_document.py
elif [ "${M1136_LAYOUT_GZIP_WIRE:-0}" = 1 ]; then
    probe=verify_gzip_wire.py
elif [ "${M1136_LAYOUT_GZIP_FORMATS:-0}" = 1 ]; then
    probe=verify_gzip_formats.py
elif [ "${M1136_LAYOUT_COPY_WITNESS:-0}" = 1 ]; then
    test "${M1136_LAYOUT_MULTIDOC_BACKEND:-0}" = 1
    probe=verify_copy_witness.py
elif [ "${M1136_LAYOUT_MULTIDOC_BACKEND:-0}" = 1 ]; then
    probe=verify_multidoc_backend.py
fi
PYTHONPATH=source python3 "$probe" "$@"
