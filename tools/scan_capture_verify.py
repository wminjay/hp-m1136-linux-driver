# SPDX-License-Identifier: GPL-2.0-or-later
"""Independent stdlib receipt checks before restoring a completed scan window.

Used with an actual owned-process wait, not as an authority from arbitrary
files. Verifies raw native IN bytes against frames, release/close accounting
and lossless Gray8 or RGB8 pixels. Does not certify physical ROI/scale or Windows ABI.
"""
from contextlib import contextmanager
import hashlib
import json
import os
import re
import stat
import struct

from driver_reimplementation import scanner_capture_profile as full_platen
from tools.scan_capture_package import read,need


BLOCK = 64 * 1024
MiB = 1024 * 1024


def stream_digest(blocks):
    digest=hashlib.sha256()
    size=0
    for data in blocks:
        digest.update(data)
        size+=len(data)
    return size,digest.digest()


def bounded_blocks(source,size):
    while size:
        block=source.read(min(BLOCK,size))
        need(block,'private file changed while reading')
        size-=len(block)
        yield block
    need(not source.read(1),'private file changed while reading')


def event_lines(source,size):
    while size:
        line=source.readline(min(32769,size+1))
        need(line and len(line)<=size and len(line)<=32768,'event order')
        size-=len(line)
        yield line
    need(not source.read(1),'private file changed while reading')


def identity(info):
    return (info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns)


class Artifacts:
    """Hash the inventory once, then read only the same private file versions."""
    def __init__(self, directory, inventory, expected_ids, image_limit, total_limit, *, large_gray=False):
        self.directory = directory
        self.inventory = inventory
        self.expected_ids = expected_ids
        self.verified = {}
        self.check_inventory()
        total = 0
        for name,fact in inventory.items():
            large_image=name in ('image.ppm','pixels.partial') or (large_gray and name=='image.pgm')
            limit = image_limit if large_image else 16*MiB
            need('/' not in name and type(fact['bytes']) is int and 0<=fact['bytes']<=limit and
                 total+fact['bytes']<=total_limit,'bounded flat artifact')
            with self.open(name, maximum=limit, initial=True) as (source,before):
                need(before[2]==fact['bytes'],'artifact content receipt')
                size,digest = stream_digest(bounded_blocks(source,fact['bytes']))
                need(size==fact['bytes'] and digest.hex()==fact['sha256'],'artifact content receipt')
            self.verified[name] = before
            total += size

    def check_inventory(self):
        unseen = set(self.inventory) | {'manifest.json'}
        with os.scandir(self.directory) as entries:
            for entry in entries:
                need(entry.name in unseen,'artifact inventory')
                unseen.remove(entry.name)
        need(not unseen,'artifact inventory')

    @contextmanager
    def open(self, name, *, maximum=None, initial=False):
        need(re.fullmatch('[A-Za-z0-9_.-]+',name) and name not in ('.','..'),'fixed relative leaf')
        expected = self.inventory[name]['bytes']
        fd = os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC,dir_fd=self.directory)
        with os.fdopen(fd,'rb') as source:
            before = os.fstat(fd)
            need(stat.S_ISREG(before.st_mode) and
                 (before.st_uid,before.st_gid,stat.S_IMODE(before.st_mode),before.st_nlink)==
                 (*self.expected_ids,0o600,1) and 0<=before.st_size<=(maximum if initial else expected),
                 'fixed private file metadata')
            key = identity(before)
            need(initial or key==self.verified[name],'private file changed while reading')
            yield source,key
            need(key==identity(os.fstat(fd)) and
                 key==identity(os.stat(name,dir_fd=self.directory,follow_symlinks=False)),
                 'private file changed while reading')

    def size(self,name):
        return self.inventory[name]['bytes']

    def blocks(self,names):
        for name in names:
            with self.open(name) as (source,_):
                yield from bounded_blocks(source,self.size(name))

    def read_small(self,name,maximum,error):
        need(self.size(name)<=maximum,error)
        with self.open(name) as (source,_):
            return source.read(maximum+1)

    def frame(self,name):
        with self.open(name) as (source,_):
            head=source.read(32)
        need(len(head)==32,'frame header');header=struct.unpack('>8I',head)
        need(header[0]==0x41535001 and header[4]==0 and header[5]==self.size(name)-32,'frame shape/status')
        return header[1],header[5],name

    def payload(self,name,maximum,error):
        return self.read_small(name,32+maximum,error)[32:]


def verify(output,stdout,stderr,wait,plan,*,expected_ids=(1000,1000),configuration_only=False):
    need(type(wait) is int and wait in (0,2,130) and type(stdout) is bytes and len(stdout)<=65536 and stderr==b'','owned scan process receipts')
    external=json.loads(stdout)
    completed=external['result']
    if completed=='scan-complete-and-closed': expected=0
    elif completed in ('scan-cancelled-and-closed','cancelled-before-open','cancelled-after-settings'): expected=130
    else: expected=2
    need(wait==expected,'known scan completion or cleanup result')
    return verify_evidence(output,external,plan,expected_ids=expected_ids,configuration_only=configuration_only)


def verify_evidence(output,external,plan,*,expected_ids,configuration_only=False,archive_fd=None):
    """Validate owned results and raw artifacts without claiming a process wait."""
    color = plan['mode'] == 'RGB8'
    dpi = plan['resolution_dpi']
    configure=full_platen.reviewed_1200(full_platen.CONFIGURATIONS_1200,plan.get('profile'),plan['mode'],dpi,plan['rect'])
    roi_1200=full_platen.reviewed_1200(full_platen.ACQUISITIONS_1200,plan.get('profile'),plan['mode'],dpi,plan['rect'])
    reviewed=configure or roi_1200
    if reviewed and not reviewed.legacy_template_policy:
        need(plan['settings_sha256']==reviewed.set_sha256,'reviewed 1200 dpi SET')
    need(type(dpi) is int and (dpi in (75,150,300,600) or configure and configuration_only or roi_1200 and not configuration_only),
         'capture plan resolution')
    if configure:
        need(plan['expected_width'] is None and plan['expected_rows'] is None and
             external.get('configuration_only') is True and external.get('scan_may_have_started') is False and
             external.get('result') in ('settings-changed-before-lock','scan-cancelled-and-closed'),
             '1200 dpi configuration-only receipt')
    if roi_1200:
        need(plan['expected_width'] is None and plan['expected_rows'] is None,'measure 1200 dpi dimensions')
    candidate=not (configure or roi_1200) and full_platen.selected(plan.get('profile'),plan['mode'],dpi,plan['rect'])
    full_color = dpi >= 300 and color
    total_limit = full_platen.ARTIFACT_BYTES if candidate else (96 if full_color else 64)*MiB
    image_limit = full_platen.IMAGE_BYTES if candidate else (32 if full_color else 16)*MiB
    manifest_limit = full_platen.MANIFEST_BYTES if candidate else 4*MiB
    entry_limit = full_platen.ARTIFACTS if candidate else 20000
    archive=roi_1200.archive if roi_1200 else None
    if archive is not None:
        total_limit=archive.total_bytes
        image_limit=archive.image_bytes
        manifest_limit=archive.manifest_bytes
        entry_limit=archive.entries
    pixel_limit = full_platen.PIXELS if candidate else (9 if dpi >= 300 else 4)*MiB
    if roi_1200:pixel_limit=roi_1200.pixels
    fd=(os.open(output,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
        if archive_fd is None else os.dup(archive_fd))
    try:
        s=os.fstat(fd);need((s.st_uid,s.st_gid,stat.S_IMODE(s.st_mode))==(*expected_ids,0o700),'private scan output')
        manifest=read(fd,'manifest.json',manifest_limit,0o600,owner=expected_ids[0],group=expected_ids[1])
        need(hashlib.sha256(manifest).hexdigest()==external['manifest_sha256'],'external manifest receipt')
        inventory=json.loads(manifest)
        need(inventory['schema']=='m1136-scan-artifacts-v1' and len(inventory['files'])<=entry_limit,'artifact inventory')
        del manifest
        files=Artifacts(fd,inventory['files'],expected_ids,image_limit,total_limit,
                        large_gray=(candidate or archive is not None) and not color)
        checked=verify_artifacts(files,external,plan,color,dpi,pixel_limit,candidate,entry_limit,roi_1200,configure)
        files.check_inventory()
        return checked
    finally:
        os.close(fd)


def verify_pixels(files,parsed,result,layout,components,extension,magic,pixel_limit,candidate,roi_1200):
    width=result['width'];height=result['height']
    need(type(width) is int and type(height) is int and width>0 and height>0,'pixel geometry')
    need(not candidate or full_platen.geometry_ok(width,height),'full platen candidate pixel geometry')
    need(not roi_1200 or roi_1200.geometry_ok(width,height),'1200 dpi ROI pixel geometry')
    raster=[];stride=None;source_bytes=0
    for operation,payload_size,name in parsed:
        if operation!=5:continue
        need(payload_size>=24,'image subheader')
        with files.open(name) as (source,_):
            source.seek(32)
            h=struct.unpack('>6I',source.read(24))
        stride_limit=full_platen.MAX_STRIDE if candidate else 65536
        if roi_1200:stride_limit=roi_1200.max_stride
        need(h[0]==layout and h[3]==1 and h[4]==width and width<=h[5]<=stride_limit,'8-bit image layout')
        if stride is None:stride=h[5]
        need(h[5]==stride,'stable row stride')
        raster.append((name,payload_size-24))
        source_bytes+=payload_size-24
    need(stride and source_bytes==stride*height*components and width*height<=pixel_limit,
         'complete untrimmed source rows')
    image=f'image.{extension}'
    prefix=f'{magic}\n{width} {height}\n255\n'.encode('ascii')
    error=f'lossless {extension.upper()} pixels'
    row_bytes=width*components
    need(files.size(image)==len(prefix)+height*row_bytes and
         files.inventory[image]['sha256']==result[f'{extension}_sha256'],error)
    channels=(1,2,0) if components==3 else (0,)
    row_size=stride*components
    pending=bytearray()
    with files.open(image) as (pixels,_):
        need(pixels.read(len(prefix))==prefix,error)
        for name,payload_bytes in raster:
            with files.open(name) as (source,_):
                source.seek(56)
                while payload_bytes:
                    length=min(row_size-len(pending),payload_bytes)
                    data=source.read(length)
                    need(len(data)==length,'complete untrimmed source rows')
                    pending.extend(data)
                    payload_bytes-=length
                    if len(pending)==row_size:
                        decoded=pixels.read(row_bytes)
                        need(len(decoded)==row_bytes,error)
                        for output,plane in enumerate(channels):
                            begin=plane*stride
                            need(decoded[output::components]==pending[begin:begin+width],error)
                        pending.clear()
        need(not pending and not pixels.read(1),error)
    return width,height


def verify_artifacts(files,external,plan,color,dpi,pixel_limit,candidate,entry_limit,roi_1200,configure):
    result=json.loads(files.read_small('result.json',65536,'closed scan result binding'))
    need(all(external.get(k)==v for k,v in result.items()) and result['plan']==plan and
         result['native_pending'] is False and result['local_closed'] is True and result['query_local_closed'] is True and
         result['protocol_ownership']=='none' and result['safe_to_retry'] is False,'closed scan result binding')
    normal=result['result']=='scan-complete-and-closed'
    cancelled_after_settings = result['result']=='cancelled-after-settings'
    cancelled = cancelled_after_settings or result['result'] in ('scan-cancelled-and-closed','cancelled-before-open')
    changed=result['result']=='settings-changed-before-lock'
    rejected=result['result']=='scan-rejected-and-closed'
    need(normal or cancelled or changed or rejected,'known scan completion or cleanup result')
    if color:
        need(plan['schema'] == 'm1136-one-rgb-scan-v1','RGB8 capture plan')
        components, layout, extension, magic = 3, 10, 'ppm', 'P6'
    else:
        need(plan['mode'] == 'Gray8' and plan['schema'] == 'm1136-one-gray-scan-v1','Gray8 capture plan')
        components, layout, extension, magic = 1, 6, 'pgm', 'P5'
    images = files.inventory.keys() & {'image.pgm', 'image.ppm'}
    need(images == ({f'image.{extension}'} if normal else set()),'completed image inventory')
    contexts={};last_facts={};received={};writes={};frames=[];intents=[];markers=[];cancellations=[]
    event_limit=full_platen.EVENT_BYTES if candidate else 4*MiB
    if roi_1200 and roi_1200.archive is not None:
        event_limit=roi_1200.archive.event_bytes
    need(0<files.size('events.jsonl')<=event_limit,'event order')
    with files.open('events.jsonl') as (source,_):
        for sequence,line in enumerate(event_lines(source,files.size('events.jsonl'))):
            need(sequence<entry_limit,'event order')
            event=json.loads(line)
            need(event['sequence']==sequence,'event order')
            kind=event['event']
            if kind=='native-return':
                key=event['context'];items=contexts.setdefault(key,[])
                need(key in ('query','capture') and event['index']==len(items) and event['result']==0,'normal native calls')
                facts=event['native'];op=event['operation']
                items.append(op);last_facts[key]=facts
                need(facts['result']==0,'native result profile')
                if op in ('read','write'):
                    need(facts['native_rc']==0 and facts['count_known']==1 and
                         0<=facts['raw_count']<=65536,'known native transfer count')
                if op=='read':
                    name=event['data_file']
                    need((files.size(name) if name is not None else 0)==facts['raw_count'],'native IN length')
                    if name is not None:received.setdefault(key,[]).append(name)
                elif op=='write':writes.setdefault(key,[]).append(facts['raw_count'])
            elif kind=='frame-return':
                need(event['index']==len(frames),'frame order');frames.append(event['file'])
            elif kind=='command-intent':intents.append(event['file'])
            elif kind in ('settings-match-return','cancelled-after-settings','scan-channel-open-intent'):markers.append(kind)
            elif kind=='cancel-request-return':cancellations.append(event['accepted'])
    for key,items in contexts.items():
        need(items[0]=='open' and items[-1]=='close' and items.count('open')==items.count('close')==1,'one context lifecycle')
        if configure or roi_1200:
            image_context=roi_1200 and key=='capture'
            max_calls=roi_1200.native_calls if image_context else full_platen.CONFIGURE_1200_NATIVE_CALLS
            max_bytes=roi_1200.native_bytes if image_context else full_platen.CONFIGURE_1200_NATIVE_BYTES
            need(len(items)<=max_calls+1 and
                 sum(writes.get(key,[]))+sum(files.size(name) for name in received.get(key,[]))<=max_bytes,
                 '1200 dpi native call and byte budget')
        last=last_facts[key]
        need(all(last[k]==1 for k in ('claimed','release_attempted','release_returned','close_returned','exit_returned')) and
             last['release_rc']==0,'normal native context cleanup')
    comparison = result.get('settings_comparison', 'exact-get-v1')
    need(comparison in ('exact-get-v1', 'projected-set-v1'), 'settings comparison policy')
    if result['result'] != 'cancelled-before-open':
        fresh=files.read_small('device-settings.bin',100,'fresh GET evidence')
        reviewed=files.read_small('reviewed-template.bin',100,'fresh GET evidence')
        reply=files.read_small('query-reply.bin',132,'fresh GET evidence')
        query_reads=received.get('query',[])
        need(len(fresh)==len(reviewed)==100 and writes.get('query')==[32] and
             sum(files.size(name) for name in query_reads)==len(reply) and
             b''.join(files.blocks(query_reads))==reply and
             files.frame('query-reply.bin')[:2]==(6,100) and reply[32:]==fresh and
             hashlib.sha256(reviewed).hexdigest()==plan['template_sha256'], 'fresh GET evidence')
        settings_match = fresh == reviewed
        if comparison == 'projected-set-v1':
            def project(data):
                projected = bytearray(data)
                struct.pack_into('>I', projected, 0x0c, dpi)
                struct.pack_into('>5I', projected, 0x3c, layout, *plan['rect'])
                struct.pack_into('>I', projected, 0x60, int(color))
                return projected
            planned = project(reviewed)
            need(planned==files.read_small('requested-settings.bin',100,'reviewed SET evidence') and
                 hashlib.sha256(planned).hexdigest()==plan['settings_sha256'], 'reviewed SET evidence')
            settings_match = project(fresh) == planned
        need(settings_match != changed, 'fresh GET comparison')
    if result['result']=='cancelled-before-open':
        need(not contexts and not frames and not intents and result['scan_may_have_started'] is False,'cancel before device open')
    elif changed or cancelled_after_settings:
        need(set(contexts)=={'query'} and not frames and not intents and
             result['scan_may_have_started'] is False and result['protocol_complete'] is False,
             'settings-only native evidence before resource lock')
        if cancelled_after_settings:
            query_ops = contexts['query']
            need(result.get('cancel_requested') is True and
                 'query-command.bin' in files.inventory and
                 files.read_small('query-command.bin',32,'cancel after known settings close')==
                 struct.pack('>8I',0x41535001,6,0,0,0,0,0,0) and
                 query_ops[:2]==['open','write'] and all(op=='read' for op in query_ops[2:-1]) and
                 markers==['settings-match-return', 'cancelled-after-settings'], 'cancel after known settings close')
    else:
        need(set(contexts)=={'query','capture'}, 'fresh matching GET and capture contexts')
        if candidate:
            need(len(contexts['capture'])<=full_platen.NATIVE_CALLS+1 and len(frames)<=full_platen.FRAMES and
                 sum(files.size(name) for name in frames)<=full_platen.WIRE_BYTES and
                 all(files.size(name)<=32+full_platen.FRAME_PAYLOAD for name in frames),
                 'full platen candidate evidence budget')
        if roi_1200:
            need(sum(files.size(name) for name in frames)<=roi_1200.wire_bytes,'1200 dpi ROI wire budget')
            if roi_1200.archive is not None:
                need(len(frames)<=roi_1200.max_frames and
                     all(files.size(name)<=32+full_platen.FRAME_PAYLOAD for name in frames),
                     '1200 dpi strip frame budget')
        need(stream_digest(files.blocks(received.get('capture',[])))==stream_digest(files.blocks(frames)),
             'native IN and parsed frames differ')
        counts=[];operations=[]
        for command in intents:
            operation,length,_=files.frame(command);operations.append(operation);counts.append(32)
            if length:counts.append(length)
        need(writes.get('capture',[])==counts,'native writes and planned segments differ')
        if roi_1200 and roi_1200.archive is not None:
            need(result.get('scan_may_have_started') is (2 in operations),
                 'strip START state differs from verified commands')
        parsed_records=[files.frame(name) for name in frames]
        parsed=[(op,length) for op,length,_ in parsed_records]
        if normal:
            need(operations==[0,7,2,1] and parsed[-1]==(1,0) and result['protocol_complete'] is True,'normal command/release sequence')
            need(parsed[:2]==[(0,0),(7,0)] and
                 [(op,length) for op,length in parsed if op in (0,7,2,1)]==[(0,0),(7,0),(2,0),(1,0)] and
                 [op for op,_ in parsed if op not in (0,7,2,1,5)]==[9,10,11,14,13,12],'single-page event order')
            requested=files.read_small('requested-settings.bin',100,'SET payload binding')
            need(files.payload(intents[1],100,'SET payload binding')==requested and
                 hashlib.sha256(requested).hexdigest()==plan['settings_sha256'],
                 'SET payload binding')
            reported_name, = (name for op,_,name in parsed_records if op==9)
            reported=files.payload(reported_name,100,'reported settings receipt')
            need(len(reported)==len(requested)==100 and
                 hashlib.sha256(reported).hexdigest()==result['reported_settings_sha256'],
                 'reported settings receipt')
            for settings in (requested,reported):
                words=struct.unpack('>25I',settings)
                need(words[3]==dpi and words[15]==layout and
                     words[24]==int(color) and ((words[14]>>8)&0xff)==0 and
                     tuple(words[16:20])==tuple(plan['rect']),'observed scan settings differ from plan')
            width,height=verify_pixels(files,parsed_records,result,layout,components,extension,magic,pixel_limit,candidate,roi_1200)
            if plan['expected_rows'] is not None:need(height==plan['expected_rows'],'expected rows')
            if plan['expected_width'] is not None:need(width==plan['expected_width'],'expected width')
        elif rejected:
            controls = [(op,length) for op,length in parsed if op in (0,1,2,3,4,7)]
            need(operations==[0,7,2,3,1] and parsed[-1]==(1,0) and
                 any(controls==[(0,0),(7,0),(2,0),(response,0),(1,0)] for response in (3,4)) and
                 result['error']=='CaptureFault' and result['state']['outcome']=='failed' and
                 result['state']['phase']=='done' and result['protocol_complete'] is False,
                 'rejected scan lacks confirmed cancellation and release')
        else:
            need(result['protocol_complete'] is False and result.get('cancel_requested') is True and
                 cancellations==[True],
                 'accepted cancellation without a completed image')
            control_frames = [(op,length) for op,length in parsed if op in (0,1,2,3,4,7)]
            need(not any(length for _,length in control_frames), 'cancel control frame payload')
            controls = [op for op, _ in control_frames]
            if operations == [0,7,2,3,1]:
                need(controls in ([0,7,2,3,1],[0,7,2,4,1]) and parsed[-1]==(1,0),
                     'active cancellation lacks device confirmation')
            elif operations == [0,7,2,1]:
                ended = controls == [0,7,2,1] and (12,0) in parsed
                aborted = controls in ([0,7,2,4,1],[0,7,4,2,1])
                need((ended or aborted) and parsed[-1]==(1,0), 'cancelled start lacks terminal device event')
            else:
                need(operations in ([],[0,1],[0,7,1]) and operations==controls and
                     (not operations or parsed[-1]==(1,0)), 'cancelled release')
    classification = {'scan-complete-and-closed':'known-scan-normal',
                      'settings-changed-before-lock':'known-settings-changed-before-lock',
                      'scan-rejected-and-closed':'known-scan-rejected'}
    return dict(classification=classification.get(result['result'],'known-scan-cancelled'),
                width=result.get('width'),height=result.get('height'),**{f'{extension}_sha256':result.get(f'{extension}_sha256')},
                file_count=len(files.inventory)+1,manifest_sha256=external['manifest_sha256'],physical_roi_verified=False)
