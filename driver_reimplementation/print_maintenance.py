# SPDX-License-Identifier: GPL-2.0-or-later
"""Interpret a fixed passive printpi survey. DATA only; no positive admission path.

Comparing endpoint snapshots is not an idle test or continuous identity proof.
No returned names are commands or a set of units authorized to be stopped.
"""
UNITS=('cups.service','cups.socket','cups.path','airsaned.service')
SECTIONS=('units','loaded_names','installed_names','target','sockets')
COUNTS=('pid_dirs','fd_dirs_listed','fd_dirs_denied','fd_dirs_other_errors','links_examined','link_denied','link_other_errors','target_links')


def need(c,msg):
    if not c:raise ValueError(msg)

def validate_capture(c):
    need(type(c) is dict and type(c.get('ok')) is bool,'section shape')
    if c['ok']:need('value' in c,'missing observed value')
    else:need('value' not in c,'failed section supplied value')

def assess_passive(report):
    need(type(report) is dict and report.get('schema')=='m1136-passive-maintenance-v1' and report.get('host')=='printpi' and type(report.get('uid')) is int and report['uid']==1000,'passive survey only')
    for k in ('ipp_jobs_queried','escl_status_queried','device_opened','services_modified'):
        need(report.get(k) is False,'not a passive survey')
    reasons=['all-queues-and-unfinished-jobs-not-queried','scanner-state-and-nonterminal-jobs-not-queried','new-submissions-not-inhibited','exclusive-maintenance-window-not-established']
    def block(code):
        if code not in reasons:reasons.append(code)
    same={};samples=[]
    for side in ('before','after'):
        sample=report[side];need(set(sample)==set(SECTIONS)|{'utc'},'unexpected sample fields');samples.append(sample)
        for k in SECTIONS:
            validate_capture(sample[k]);
            if not sample[k]['ok']:block(k+'-unavailable')
    for k in SECTIONS:
        a,b=(s[k] for s in samples);same[k]=a['value']==b['value'] if a['ok'] and b['ok'] else None
        if same[k] is False:block(k+'-changed')
    activations=set();extra_loaded=set();extra_installed=set();active=set();connections=set();drivers=set()
    for sample in samples:
        if sample['units']['ok']:
            units=sample['units']['value'];need(set(units)==set(UNITS),'unit coverage')
            for name,v in units.items():
                need(type(v) is dict and v['Id']==name and all(type(v.get(k)) is str and v[k] for k in ('LoadState','ActiveState','SubState')),'invalid unit state')
                if v['LoadState']!='loaded':block('unit-not-loaded')
                if v['ActiveState']=='active':active.add(name);block('existing-stack-active')
                elif v['ActiveState']!='inactive':block('unit-not-in-stable-inactive-state')
                for other in v.get('Triggers','').split():activations.add((name,other))
                for other in v.get('TriggeredBy','').split():activations.add((other,name))
        for k,dest in (('loaded_names',extra_loaded),('installed_names',extra_installed)):
            if sample[k]['ok']:
                names=sample[k]['value'];need(type(names) is list and len(names)<=96 and len(set(names))==len(names) and all(type(n) is str for n in names),'unit inventory');dest.update(set(names)-set(UNITS))
        if sample['target']['ok']:
            t=sample['target']['value'];need(t['fixed_identity_matches'] is True and t['node']=='/dev/bus/usb/001/007' and t['rdev']==[189,6] and len(t['interface_drivers'])==3,'target profile')
            for i,d in enumerate(t['interface_drivers']):
                if d is not None:need(type(d) is str and d,'driver name');drivers.add((i,d));block('target-interface-has-kernel-driver')
        if sample['sockets']['ok']:
            sock=sample['sockets']['value']
            for family in ('tcp4','tcp6'):
                for role in ('ipp','escl','saned'):
                    c=sock[family][role];need(set(c)=={'established','listen','other'} and all(type(n) is int and 0<=n<=4096 for n in c.values()),'port counts')
                    if c['established']:connections.add((family,role));block('selected-port-has-established-connection')
    if extra_loaded or extra_installed:block('other-matching-units-require-classification')
    cap=report['visible_holders'];validate_capture(cap);coverage='unknown';count=None
    if cap['ok']:
        h=cap['value'];need(set(h)==set(COUNTS)|{'capped'} and type(h['capped']) is bool and all(type(h[k]) is int and h[k]>=0 for k in COUNTS),'fd scan counts')
        need(0<h['pid_dirs']<=512 and h['pid_dirs']==sum(h[k] for k in ('fd_dirs_listed','fd_dirs_denied','fd_dirs_other_errors')) and
             h['link_denied']+h['link_other_errors']+h['target_links']<=h['links_examined']<=32768,'fd count partition')
        count=h['target_links'];coverage='partial' if h['capped'] or any(h[k] for k in ('fd_dirs_denied','fd_dirs_other_errors','link_denied','link_other_errors')) else 'visible-paths-sampled'
        if count:block('visible-target-fd')
    if coverage!='visible-paths-sampled':block('holder-visibility-incomplete')
    block('fd-snapshot-not-exclusive-ownership');block('external-activation-sources-not-excluded')
    # Deliberately never emits a pause/restore recipe: nothing was stopped,
    # and no amount of passive sampling answers the queue/scanner predicates.
    return dict(schema='m1136-passive-maintenance-assessment-v1',disposition='blocked',reasons=reasons,
                section_equal_at_endpoints=same,active_at_either_sample=sorted(active),observed_trigger_edges=sorted(activations),
                other_loaded_names=sorted(extra_loaded),other_installed_names=sorted(extra_installed),established_port_groups=sorted(connections),
                observed_kernel_bindings=sorted(drivers),holder_coverage=coverage,visible_target_fd_links=count,
                queue_job_state='unknown',scanner_job_state='unknown',pause_permitted=False,restore_required=False,submit_permitted=False)
