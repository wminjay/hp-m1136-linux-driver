"""Read only the owned lab VM's advertised serial PTY into a private raw log."""
from pathlib import Path
import hashlib
import json
import os
import select
import signal
import subprocess
import time
import tty

HERE = Path(__file__).resolve().parent
VM = 'BDC3CA04-069D-4028-8525-97170877F939'
UTMCTL = '/Applications/UTM.app/Contents/MacOS/utmctl'
started = time.monotonic()
stop = False


def stopping(signum, frame):
    global stop
    stop = True


signal.signal(signal.SIGTERM, stopping)
signal.signal(signal.SIGINT, stopping)
script = ('tell application "UTM"\nset vm to first virtual machine whose id is "' + VM +
          '"\nif status of vm is not started then error "Lab is not running"\n' +
          'return address of serial port 1 of vm\nend tell')
r = subprocess.run(['/usr/bin/osascript', '-e', script], capture_output=True, text=True, timeout=10)
assert r.returncode == 0, r.stderr
address = r.stdout.strip()
assert address.startswith('/dev/ttys') and address[9:].isalnum(), address
fd = os.open(address, os.O_RDONLY | os.O_NOCTTY | os.O_NONBLOCK)
tty.setraw(fd)
print(json.dumps(dict(status='capturing-owned-VM-serial', vm=VM, address=address)), flush=True)
tail = b''
reason = 'stopped'
log = HERE / 'serial.raw'
try:
    with log.open('xb') as output:
        os.chmod(log, 0o600)
        while not stop and time.monotonic() - started < 7200:
            ready, _, _ = select.select([fd], [], [], 1)
            if not ready:
                continue
            data = os.read(fd, 65536)
            if not data:
                reason = 'PTY-EOF'
                break
            output.write(data)
            output.flush()
            os.write(1, data)
            tail = (tail + data)[-4096:]
            if b'M1136_LAB_TESTS_DONE' in tail:
                reason = 'guest-tests-done-marker'
                break
finally:
    os.close(fd)
    raw = log.read_bytes() if log.exists() else b''
    result = dict(vm=VM, address=address, reason=reason, bytes=len(raw),
                  sha256=hashlib.sha256(raw).hexdigest(), seconds=time.monotonic()-started)
    (HERE / 'serial-receipt.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result), flush=True)
