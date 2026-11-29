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


def verify(output,stdout,stderr,wait,plan,*,expected_ids=(1000,1000)):
    need(type(wait) is int and wait in (0,2,130) and type(stdout) is bytes and len(stdout)<=65536 and stderr==b'','owned scan process receipts')
    external=json.loads(stdout)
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
            need('/' not in name and 0<=fact['bytes']<=16*1024*1024,'bounded flat artifact')
            data=take(name,16*1024*1024);total+=len(data)
            need(total<=64*1024*1024 and len(data)==fact['bytes'] and hashlib.sha256(data).hexdigest()==fact['sha256'],'artifact content receipt')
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
    color = plan['mode'] == 'RGB8'
    dpi = plan['resolution_dpi']
    need(type(dpi) is int and dpi in (150,300),'capture plan resolution')
    pixel_limit = (9 if dpi == 300 and not color else 4) * 1024 * 1024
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
        return header[1],data[32:]
    if result['result']=='cancelled-before-open':
        need(not contexts and not frames and not intents and result['scan_may_have_started'] is False,'cancel before device open')
    elif changed or cancelled_after_settings:
        need(set(contexts)=={'query'} and writes.get('query')==[32] and not frames and not intents and
             result['scan_may_have_started'] is False and result['protocol_complete'] is False and
             b''.join(received.get('query',[]))==files['query-reply.bin'] and
             frame(files['query-reply.bin'])==(6,files['device-settings.bin']) and len(files['device-settings.bin'])==100 and
             len(files['reviewed-template.bin'])==100 and
             hashlib.sha256(files['reviewed-template.bin']).hexdigest()==plan['template_sha256'],
             'settings-only native evidence before resource lock')
        if changed:
            need(files['device-settings.bin']!=files['reviewed-template.bin'], 'known settings change before resource lock')
        else:
            markers = [event['event'] for event in events if event['event'] in
                       ('settings-match-return', 'cancelled-after-settings', 'scan-channel-open-intent')]
            query_ops = [item['operation'] for item in contexts['query']]
            need(files['device-settings.bin']==files['reviewed-template.bin'] and result.get('cancel_requested') is True and
                 files.get('query-command.bin')==struct.pack('>8I',0x41535001,6,0,0,0,0,0,0) and
                 query_ops[:2]==['open','write'] and all(op=='read' for op in query_ops[2:-1]) and
                 markers==['settings-match-return', 'cancelled-after-settings'], 'cancel after known settings close')
    else:
        need(set(contexts)=={'query','capture'} and writes.get('query')==[32] and
             b''.join(received.get('query',[]))==files['query-reply.bin'] and
             frame(files['query-reply.bin'])==(6,files['reviewed-template.bin']) and
             len(files['reviewed-template.bin'])==100 and
             hashlib.sha256(files['reviewed-template.bin']).hexdigest()==plan['template_sha256'],'fresh matching GET evidence')
        need(b''.join(received.get('capture',[]))==b''.join(frames),'native IN and parsed frames differ')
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
            source=b''.join(source)
            need(stride and len(source)==stride*height*components and width*height<=pixel_limit,'complete untrimmed source rows')
            if color:
                pixels = bytearray(width * height * 3)
                for row in range(height):
                    blue = row * stride * 3
                    red, green = blue + stride, blue + stride * 2
                    start, end = row * width * 3, (row + 1) * width * 3
                    pixels[start:end:3] = source[red:red+width]
                    pixels[start+1:end:3] = source[green:green+width]
                    pixels[start+2:end:3] = source[blue:blue+width]
            else:
                pixels=b''.join(source[i:i+width] for i in range(0,len(source),stride))
            image = f'{magic}\n{width} {height}\n255\n'.encode('ascii') + pixels
            need(image==files[f'image.{extension}'] and hashlib.sha256(image).hexdigest()==result[f'{extension}_sha256'],
                 f'lossless {extension.upper()} pixels')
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
            need(result['protocol_complete'] is False,'cancel is not a completed image')
            if operations:need(operations[0]==0 and operations[-1]==1 and parsed[-1]==(1,b''),'cancelled release')
    classification = {'scan-complete-and-closed':'known-scan-normal',
                      'settings-changed-before-lock':'known-settings-changed-before-lock',
                      'scan-rejected-and-closed':'known-scan-rejected'}
    return dict(classification=classification.get(result['result'],'known-scan-cancelled'),
                width=result.get('width'),height=result.get('height'),**{f'{extension}_sha256':result.get(f'{extension}_sha256')},
                file_count=len(inventory['files'])+1,manifest_sha256=external['manifest_sha256'],physical_roi_verified=False)
