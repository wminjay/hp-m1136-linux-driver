# SPDX-License-Identifier: GPL-2.0-or-later
"""Reviewed fixed-page package entry, with a genuinely read-only review mode.

No actions at import. The external package digest selects exact source, scope
and root payload bytes. Review never reserves, starts a process, queries a job
endpoint, invokes sudo or opens USB. Execution must be separately authorized;
the digest and command name are integrity bindings, not operator permission.
"""
import hashlib
import json
import os
from pathlib import Path
import signal
import stat
import sys

from tools import print_first_page_control as control
from tools import print_first_page_root_client as client
from tools import print_first_page_window as window
from driver_reimplementation.print_first_page_registry import open_first_page_registry

EXTRA_MODULES=('tools.print_first_page_control','tools.print_first_page_root_client','tools.print_first_page_entry',
    'driver_reimplementation.print_first_page_prelaunch','driver_reimplementation.print_first_page_registry',
    'driver_reimplementation.print_first_page_scope','driver_reimplementation.print_first_page_authority',
    'driver_reimplementation.print_runtime_text')
SOURCES=tuple(dict.fromkeys((*client.MODULES,*EXTRA_MODULES)))
FILES=tuple(n.replace('.','/')+'.py' for n in SOURCES)+('scope.json','root-payload.json','page/manifest.json','page/offline-only.job')


class EntryFault(ValueError):
    pass


def need(value,why):
    if not value:raise EntryFault(why)


def package_manifest(files):
    """Local packaging only. The external digest is reviewed independently."""
    need(type(files) is dict and set(files)==set(FILES) and all(type(v) is bytes for v in files.values()),'exact package inventory')
    return client.encoded(dict(schema='m1136-fixed-first-page-package-v1',
        files={name:dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest()) for name,data in files.items()},
        scope_sha256=hashlib.sha256(files['scope.json']).hexdigest(),root_payload_sha256=hashlib.sha256(files['root-payload.json']).hexdigest()))


def verify_package(directory,manifest,expected_sha256):
    need(type(manifest) is bytes and 0<len(manifest)<=16384 and type(expected_sha256) is str and
         hashlib.sha256(manifest).hexdigest()==expected_sha256,'external package pin')
    meta=json.loads(manifest)
    need(type(meta) is dict and client.encoded(meta)==manifest and set(meta)=={'schema','files','scope_sha256','root_payload_sha256'} and
         meta['schema']=='m1136-fixed-first-page-package-v1' and type(meta['files']) is dict and set(meta['files'])==set(FILES),'package schema/inventory')
    control.private_directory(directory)
    result={}
    for name,fact in meta['files'].items():
        need(type(fact) is dict and set(fact)=={'bytes','sha256'} and type(fact['bytes']) is int and 0<fact['bytes']<=1_000_000 and
             type(fact['sha256']) is str,'package file bounds')
        result[name]=control.pinned_file(directory/name,fact['bytes'],fact['sha256'],1000,(0o400,))[0]
    need(package_manifest(result)==manifest,'package file relationships')
    need(client.payload_from_sources({n:result[n.replace('.','/')+'.py'] for n in client.MODULES})==result['root-payload.json'],
         'root payload differs from packaged sources')
    return meta,result


def review(directory,manifest,*,expected_package_sha256):
    """Current public metadata and pinned file reads, no reservation or launch."""
    control.platform_check()
    meta,files=verify_package(directory,manifest,expected_package_sha256)
    policy=control.facts.parse_scope(files['scope.json'],meta['scope_sha256'])
    control.page.VerifiedJob(files['page/manifest.json'],files['page/offline-only.job'],control.page.MANIFEST,control.page.JOB,2807)
    current=control.address();need(current==policy['device']['address'],'reviewed physical address changed')
    with open_first_page_registry() as (fd,check):
        check();s=os.fstat(fd)
        need((s.st_dev,s.st_ino)==(policy['registry']['dev'],policy['registry']['ino']),'reviewed registry changed')
        need(os.listdir(fd)==[],'formal registry already consumed; no retry')
        check()
    anchor=Path('/var/lib/m1136-first-page')
    need(not any(os.path.lexists(anchor/name) for name in ('approval','window.once')),'administrative attempt already consumed')
    control.pinned_file(control.BACKEND,control.scope_policy.BACKEND_BYTES,control.scope_policy.BACKEND,1000,(0o500,))
    specs=control.runtime_specs(control.BACKEND)
    units=window.snapshot()
    need(all(units[name]['ActiveState']=='active' for name in ('cups.socket','cups.service','airsaned.service')),
         'required existing status endpoints are inactive')
    return dict(result='fixed-first-page-review-returned',package_sha256=expected_package_sha256,
        scope_sha256=meta['scope_sha256'],root_payload_sha256=meta['root_payload_sha256'],address=current,
        registry_dev=s.st_dev,registry_ino=s.st_ino,registry_entries=[],units=units,runtime_files=len(specs),
        root_invocations=0,backend_executions=0,services_modified=False,formal_attempt_consumed=False,
        decision_bytes=0,usb_opened=False,paper_verified=False),files,meta


def execute(directory,manifest,*,expected_package_sha256):
    """One separately authorized operation; never call this as a preflight."""
    _review,files,meta=review(directory,manifest,expected_package_sha256=expected_package_sha256)
    controller=control.FirstPageController()
    need(signal.getsignal(signal.SIGCHLD)==signal.SIG_DFL,'dedicated child wait owner required')
    for signum in (signal.SIGINT,signal.SIGTERM):signal.signal(signum,lambda _s,_f:controller.request_stop())
    root=os.open(directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
    try:
        # Do not adopt a prior invocation, even if formal reservation was not
        # reached. The entry marker is separate from all native/root names.
        control.new_file(root,'entry.once',client.encoded(dict(schema='m1136-first-page-entry-once-v1',
            package_sha256=expected_package_sha256,parent_pid=os.getpid())),0o600)
    finally:os.close(root)
    controller.active()
    return controller.run(files['page/manifest.json'],files['page/offline-only.job'],files['scope.json'],files['root-payload.json'],
        reviewed_scope_sha256=meta['scope_sha256'],reviewed_payload_sha256=meta['root_payload_sha256'])


def main():
    need(len(sys.argv)==3 and sys.argv[1] in ('--review','--execute-reviewed-first-page'),'explicit review or reviewed first-page command and package pin required')
    directory=Path(__file__).resolve().parents[1]
    manifest=(directory/'package.json').read_bytes()
    if sys.argv[1]=='--review':result=review(directory,manifest,expected_package_sha256=sys.argv[2])[0]
    else:result=execute(directory,manifest,expected_package_sha256=sys.argv[2])
    print(client.encoded(result).decode(),flush=True)
    return 0 if result['result'] in ('fixed-first-page-review-returned','first-page-host-flow-returned') else 2


if __name__=='__main__':raise SystemExit(main())
