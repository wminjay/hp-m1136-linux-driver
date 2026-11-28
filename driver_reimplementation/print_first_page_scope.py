# SPDX-License-Identifier: GPL-2.0-or-later
"""Reviewable scope for the one fixed acceptance page; no authorization or I/O."""
import hashlib
import json

BACKEND = 'bb00f6b455f632adc6d1f207b9c9019e345878dc8eef3b9dab21f21c2c3d5b97'
BACKEND_BYTES = 50048
MANIFEST = '2dc06d8992cace8d331654711c02cd788f7c1f3e416b88f9b10ee21c07492b4d'
JOB = '5fdd2ce82d546594c6ea2332176c30d5fe8803450bb4eb6627211ad3c8428623'
STOP_UNITS = ('cups.socket', 'cups.path', 'cups.service', 'airsaned.service')


def make_scope(*, current_address, registry_dev, registry_ino):
    """Sources of the address/directory observations must be checked elsewhere.

    The resulting bytes are presented for independent review. Their existence
    and digest do not permit service changes, root issuance or device access.
    """
    if (type(current_address) is not int or not 1 <= current_address <= 127 or
        type(registry_dev) is not int or not 0 <= registry_dev < 2**64 or
        type(registry_ino) is not int or not 1 <= registry_ino < 2**64):
        raise ValueError('fresh address and registry identity required')
    scope = dict(schema='m1136-first-page-issue-scope-v1', backend_sha256=BACKEND, backend_bytes=BACKEND_BYTES,
                 manifest_sha256=MANIFEST, job_sha256=JOB, job_bytes=2807,
                 device=dict(bus=1,address=current_address,ports=[1,3],serial='000000000QHDAGR6PR1a'),
                 budgets=dict(call_ms=5000,total_ms=20000), registry=dict(dev=registry_dev,ino=registry_ino),
                 stop_units=list(STOP_UNITS), restore='original-active-only-after-known-host-cleanup',
                 new_submissions='operator-coordinated-quiet', attempts=1, retry='never-after-unknown')
    return json.dumps(scope,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode('ascii')


def scope_digest(scope):
    if type(scope) is not bytes or not 0 < len(scope) <= 4096:
        raise ValueError('bounded scope bytes required')
    return hashlib.sha256(scope).hexdigest()
