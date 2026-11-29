"""Independent stdlib receipt checks before restoring a completed scan window.

Used with an actual owned-process wait, not as an authority from arbitrary
files. Verifies raw native IN bytes against frames, release/close accounting
and lossless Gray8 or RGB8 pixels. Does not certify physical ROI/scale or Windows ABI.
"""
from contextlib import ExitStack
import hashlib
import json
import os
import stat
import struct

from tools.scan_capture_package import read,need


def stream_digest(blocks):
    digest=hashlib.sha256()
    size=0
    for data in blocks:
        digest.update(data)
        size+=len(data)
    return size,digest.digest()


def verify(output,stdout,stderr,wait,plan,*,expected_ids=(1000,1000)):
    need(type(wait) is int and wait in (0,2,130) and type(stdout) is bytes and len(stdout)<=65536 and stderr==b'','owned scan process receipts')
    external=json.loads(stdout)
    color = plan['mode'] == 'RGB8'
    dpi = plan['resolution_dpi']
    need(type(dpi) is int and dpi in (75,150,300,600),'capture plan resolution')
    full_color = dpi >= 300 and color
    total_limit = (96 if full_color else 64)*1024*1024
    pixel_limit = (9 if dpi >= 300 else 4)*1024*1024
    with ExitStack() as stack:
        fd=os.open(output,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC);stack.callback(os.close,fd)
        s=os.fstat(fd);need((s.st_uid,s.st_gid,stat.S_IMODE(s.st_mode))==(*expected_ids,0o700),'private scan output')
        def take(name,maximum):return read(fd,name,maximum,0o600,owner=expected_ids[0],group=expected_ids[1])
        manifest=take('manifest.json',4*1024*1024)
        need(hashlib.sha256(manifest).hexdigest()==external['manifest_sha256'],'external manifest receipt')
        inventory=json.loads(manifest)
        need(inventory['schema']=='m1136-scan-artifacts-v1' and len(inventory['files'])<=20000 and
             set(os.listdir(fd))==set(inventory['files'])|{'manifest.json'},'artifact inventory')
        files={};total=0
        for name,fact in inventory['files'].items():
            limit=(32 if full_color and name in ('image.ppm','pixels.partial') else 16)*1024*1024
            need('/' not in name and 0<=fact['bytes']<=limit and total+fact['bytes']<=total_limit,'bounded flat artifact')
            data=take(name,limit);total+=len(data)
            need(total<=total_limit and len(data)==fact['bytes'] and hashlib.sha256(data).hexdigest()==fact['sha256'],'artifact content receipt')
            files[name]=data
    result=json.loads(files['result.json'])
    need(all(external.get(k)==v for k,v in result.items()) and result['plan']==plan and
         result['native_pending'] is False and result['local_closed'] is True and result['query_local_closed'] is True and
         result['protocol_ownership']=='none' and result['safe_to_retry'] is False,'closed scan result binding')
    normal=result['result']=='scan-complete-and-closed'
    cancelled_after_settings = result['result']=='cancelled-after-settings'
    cancelled = cancelled_after_settings or result['result'] in ('scan-cancelled-and-closed','cancelled-before-open')
    changed=result['result']=='settings-changed-before-lock'
    rejected=result['result']=='scan-rejected-and-closed'
    need((normal and wait==0) or (cancelled and wait==130) or ((changed or rejected) and wait==2),
         'known scan completion or cleanup result')
    if color:
        need(plan['schema'] == 'm1136-one-rgb-scan-v1','RGB8 capture plan')
        components, layout, extension, magic = 3, 10, 'ppm', 'P6'
    else:
        need(plan['mode'] == 'Gray8' and plan['schema'] == 'm1136-one-gray-scan-v1','Gray8 capture plan')
        components, layout, extension, magic = 1, 6, 'pgm', 'P5'
    images = set(files) & {'image.pgm', 'image.ppm'}
    need(images == ({f'image.{extension}'} if normal else set()),'completed image inventory')
    events=[json.loads(line) for line in files['events.jsonl'].splitlines()]
    need(events and [e['sequence'] for e in events]==list(range(len(events))),'event order')
    contexts={};received={};writes={};frames=[];intents=[]
    for event in events:
        if event['event']=='native-return':
            key=event['context'];items=contexts.setdefault(key,[])
            need(key in ('query','capture') and event['index']==len(items) and event['result']==0,'normal native calls')
            items.append(event);facts=event['native'];op=event['operation']
            need(facts['result']==0,'native result profile')
            if op in ('read','write'):
                need(facts['native_rc']==0 and facts['count_known']==1 and 0<=facts['raw_count']<=65536,'known native transfer count')
            if op=='read':
                data=files[event['data_file']] if event['data_file'] is not None else b''
                need(len(data)==facts['raw_count'],'native IN length');received.setdefault(key,[]).append(data)
            elif op=='write':writes.setdefault(key,[]).append(facts['raw_count'])
        elif event['event']=='frame-return':
            need(event['index']==len(frames),'frame order');frames.append(files[event['file']])
        elif event['event']=='command-intent':intents.append(files[event['file']])
    for key,items in contexts.items():
        need(items[0]['operation']=='open' and items[-1]['operation']=='close' and
             sum(e['operation']=='open' for e in items)==sum(e['operation']=='close' for e in items)==1,'one context lifecycle')
        last=items[-1]['native']
        need(all(last[k]==1 for k in ('claimed','release_attempted','release_returned','close_returned','exit_returned')) and
             last['release_rc']==0,'normal native context cleanup')
    def frame(data):
        need(len(data)>=32,'frame header');header=struct.unpack('>8I',data[:32])
        need(header[0]==0x41535001 and header[4]==0 and header[5]==len(data)-32,'frame shape/status')
        return header[1],memoryview(data)[32:]
    comparison = result.get('settings_comparison', 'exact-get-v1')
    need(comparison in ('exact-get-v1', 'projected-set-v1'), 'settings comparison policy')
    if result['result'] != 'cancelled-before-open':
        fresh, reviewed = files['device-settings.bin'], files['reviewed-template.bin']
        need(len(fresh)==len(reviewed)==100 and writes.get('query')==[32] and
             b''.join(received.get('query',[]))==files['query-reply.bin'] and
             frame(files['query-reply.bin'])==(6,fresh) and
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
            need(planned==files['requested-settings.bin'] and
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
            markers = [event['event'] for event in events if event['event'] in
                       ('settings-match-return', 'cancelled-after-settings', 'scan-channel-open-intent')]
            query_ops = [item['operation'] for item in contexts['query']]
            need(result.get('cancel_requested') is True and
                 files.get('query-command.bin')==struct.pack('>8I',0x41535001,6,0,0,0,0,0,0) and
                 query_ops[:2]==['open','write'] and all(op=='read' for op in query_ops[2:-1]) and
                 markers==['settings-match-return', 'cancelled-after-settings'], 'cancel after known settings close')
    else:
        need(set(contexts)=={'query','capture'}, 'fresh matching GET and capture contexts')
        need(stream_digest(received.get('capture',[]))==stream_digest(frames),'native IN and parsed frames differ')
        counts=[];operations=[]
        for command in intents:
            operation,payload=frame(command);operations.append(operation);counts.append(32)
            if payload:counts.append(len(payload))
        need(writes.get('capture',[])==counts,'native writes and planned segments differ')
        parsed=[frame(data) for data in frames]
        if normal:
            need(operations==[0,7,2,1] and parsed[-1]==(1,b'') and result['protocol_complete'] is True,'normal command/release sequence')
            need(parsed[:2]==[(0,b''),(7,b'')] and
                 [(op,payload) for op,payload in parsed if op in (0,7,2,1)]==[(0,b''),(7,b''),(2,b''),(1,b'')] and
                 [op for op,payload in parsed if op not in (0,7,2,1,5)]==[9,10,11,14,13,12],'single-page event order')
            requested=files['requested-settings.bin']
            need(intents[1][32:]==requested and hashlib.sha256(requested).hexdigest()==plan['settings_sha256'],
                 'SET payload binding')
            reported, = (payload for op,payload in parsed if op==9)
            need(len(reported)==len(requested)==100 and
                 hashlib.sha256(reported).hexdigest()==result['reported_settings_sha256'],
                 'reported settings receipt')
            for settings in (requested,reported):
                words=struct.unpack('>25I',settings)
                need(words[3]==dpi and words[15]==layout and
                     words[24]==int(color) and ((words[14]>>8)&0xff)==0 and
                     tuple(words[16:20])==tuple(plan['rect']),'observed scan settings differ from plan')
            width=result['width'];height=result['height'];need(type(width) is int and type(height) is int and width>0 and height>0,'pixel geometry')
            source=[];stride=None
            for operation,payload in parsed:
                if operation!=5:continue
                need(len(payload)>=24,'image subheader');h=struct.unpack('>6I',payload[:24])
                need(h[0]==layout and h[3]==1 and h[4]==width and width<=h[5]<=65536,'8-bit image layout')
                if stride is None:stride=h[5]
                need(h[5]==stride,'stable row stride');source.append(payload[24:])
            source=memoryview(b''.join(source))
            need(stride and len(source)==stride*height*components and width*height<=pixel_limit,'complete untrimmed source rows')
            image=files[f'image.{extension}']
            prefix=f'{magic}\n{width} {height}\n255\n'.encode('ascii')
            error=f'lossless {extension.upper()} pixels'
            need(image.startswith(prefix) and len(image)==len(prefix)+width*height*components and
                 hashlib.sha256(image).hexdigest()==result[f'{extension}_sha256'],error)
            pixels=memoryview(image)[len(prefix):]
            channels=(1,2,0) if color else (0,)
            for row in range(height):
                start=row*width*components
                decoded=pixels[start:start+width*components]
                offset=row*stride*components
                for output,plane in enumerate(channels):
                    begin=offset+plane*stride
                    need(decoded[output::components]==source[begin:begin+width],error)
            if plan['expected_rows'] is not None:need(height==plan['expected_rows'],'expected rows')
            if plan['expected_width'] is not None:need(width==plan['expected_width'],'expected width')
        elif rejected:
            controls = [(op,payload) for op,payload in parsed if op in (0,1,2,3,4,7)]
            need(operations==[0,7,2,3,1] and parsed[-1]==(1,b'') and
                 any(controls==[(0,b''),(7,b''),(2,b''),(response,b''),(1,b'')] for response in (3,4)) and
                 result['error']=='CaptureFault' and result['state']['outcome']=='failed' and
                 result['state']['phase']=='done' and result['protocol_complete'] is False,
                 'rejected scan lacks confirmed cancellation and release')
        else:
            need(result['protocol_complete'] is False and result.get('cancel_requested') is True and
                 [event['accepted'] for event in events if event['event']=='cancel-request-return']==[True],
                 'accepted cancellation without a completed image')
            control_frames = [(op, payload) for op, payload in parsed if op in (0,1,2,3,4,7)]
            need(not any(payload for _, payload in control_frames), 'cancel control frame payload')
            controls = [op for op, _ in control_frames]
            if operations == [0,7,2,3,1]:
                need(controls in ([0,7,2,3,1],[0,7,2,4,1]) and parsed[-1]==(1,b''),
                     'active cancellation lacks device confirmation')
            elif operations == [0,7,2,1]:
                ended = controls == [0,7,2,1] and (12,b'') in parsed
                aborted = controls in ([0,7,2,4,1],[0,7,4,2,1])
                need((ended or aborted) and parsed[-1]==(1,b''), 'cancelled start lacks terminal device event')
            else:
                need(operations in ([],[0,1],[0,7,1]) and operations==controls and
                     (not operations or parsed[-1]==(1,b'')), 'cancelled release')
    classification = {'scan-complete-and-closed':'known-scan-normal',
                      'settings-changed-before-lock':'known-settings-changed-before-lock',
                      'scan-rejected-and-closed':'known-scan-rejected'}
    return dict(classification=classification.get(result['result'],'known-scan-cancelled'),
                width=result.get('width'),height=result.get('height'),**{f'{extension}_sha256':result.get(f'{extension}_sha256')},
                file_count=len(inventory['files'])+1,manifest_sha256=external['manifest_sha256'],physical_roi_verified=False)
