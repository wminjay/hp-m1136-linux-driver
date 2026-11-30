"""Synthetic independent native/frame/pixel receipt checks; no root or USB."""
import hashlib
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from driver_reimplementation.scanner_capture_run import run
from driver_reimplementation.scanner_capture_profile import CAPTURE_1200, CONFIGURE_1200_RECT
from driver_reimplementation.scanner_capture_files import encoded
from driver_reimplementation.scanner_capture import flatbed_settings
from driver_reimplementation.scanner_settings import ScanRect
from driver_reimplementation.scanner_transport_simulation import ScriptedBackend,ManualClock
from driver_reimplementation.scanner_wire import ImageDataHeader
from test_scanner_capture import frame,settings,stream
from tools import scan_capture_package,scan_capture_verify
from tools.scan_capture_verify import verify


class RecordedBackend(ScriptedBackend):
    """Fabricated native facts, explicitly confined to this test fixture."""
    def __init__(self,*a,**kw):super().__init__(*a,**kw);self.history=[]
    def record(self,operation,count=-1,data=b''):
        facts=dict(result=0,native_rc=0,raw_count=count,count_known=int(operation in ('read','write')),
                   claim_attempted=1,claimed=1,release_attempted=int(operation=='close'),release_returned=int(operation=='close'),
                   release_rc=0,close_returned=int(operation=='close'),exit_returned=int(operation=='close'))
        self.history.append(SimpleNamespace(operation=operation,result=0,native=facts,data=data))
    def claim(self,ms):r=super().claim(ms);self.record('open');return r
    def write(self,h,data,ms):r=super().write(h,data,ms);self.record('write',r.count);return r
    def read(self,h,n,ms):r=super().read(h,n,ms);self.record('read',len(r.data),r.data);return r
    def close(self,h,ms):r=super().close(h,ms);self.record('close');return r


class Verify(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.TemporaryDirectory();self.addCleanup(self.directory.cleanup)
        self.output=Path(self.directory.name)/'scan';clock=ManualClock();template=settings().to_wire()
        prior=settings().with_words({0x0c:300,0x3c:10,0x48:90,0x4c:80,0x60:1}).to_wire()
        self.backends=[RecordedBackend(clock,incoming=frame(6,prior).to_wire()),
                       RecordedBackend(clock,incoming=b''.join(f.to_wire() for f in stream((b'abcXde',b'fY'))))]
        self.index=0
        def factory():
            b=self.backends[self.index];self.index+=1;return b
        self.external=run(self.output,template,ScanRect(0,0,100,100),factory,clock=clock,expected_width=3,expected_rows=2)
        self.plan=self.external['plan']

    def assess(self,wait=0,stderr=b''):
        return verify(self.output,encoded(self.external),stderr,wait,self.plan,expected_ids=(os.geteuid(),os.getegid()))

    def reseal(self):
        manifest=json.loads((self.output/'manifest.json').read_bytes())
        for name in manifest['files']:
            data=(self.output/name).read_bytes();manifest['files'][name]=dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
        data=encoded(manifest);(self.output/'manifest.json').write_bytes(data)
        self.external['manifest_sha256']=hashlib.sha256(data).hexdigest()

    def test_normal_raw_counts_frames_and_pixels_agree(self):
        r=self.assess();self.assertEqual(r['classification'],'known-scan-normal');self.assertEqual((r['width'],r['height']),(3,2))
        self.assertFalse(r['physical_roi_verified'])

    def test_preserved_get_bytes_cannot_change_in_a_success_receipt(self):
        query=next(path for path in self.output.glob('query-native-*.bin') if path.stat().st_size==100)
        altered=bytearray(query.read_bytes());altered[0x20]^=1
        query.write_bytes(altered)
        (self.output/'device-settings.bin').write_bytes(altered)
        (self.output/'query-reply.bin').write_bytes(frame(6,bytes(altered)).to_wire())
        self.reseal()
        with self.assertRaisesRegex(ValueError,'fresh GET comparison'):
            self.assess()

    def test_rgb_ppm_uses_all_complete_brg_rows(self):
        source = b'123XabcYABCZ456XdefYDEFZ'
        for dpi, data in ((75, source), (150, source), (150, source[:-1]), (300, source), (600, source)):
            with self.subTest(dpi=dpi, length=len(data)):
                output = self.output.parent / f'rgb-{dpi}-{len(data)}'
                clock = ManualClock()
                template = settings()
                rect = ScanRect(10,20,110,120)
                requested = flatbed_settings(template,rect,'RGB8',dpi=dpi)
                events = stream(())
                events[3] = frame(9,requested.to_wire())
                header = ImageDataHeader((10,99,77,1,3,4)).to_wire()
                events[6:6] = [frame(5,header+chunk) for chunk in (data[:5],data[5:17],data[17:])]
                backends = iter([RecordedBackend(clock,incoming=frame(6,template.to_wire()).to_wire()),
                                 RecordedBackend(clock,incoming=b''.join(event.to_wire() for event in events))])
                result = run(output,template.to_wire(),rect,lambda:next(backends),clock=clock,
                             expected_width=3,expected_rows=2,mode='RGB8',dpi=dpi)
                self.assertEqual((output/'requested-settings.bin').read_bytes(),requested.to_wire())
                self.assertFalse((output/'image.pgm').exists())
                if len(data) != len(source):
                    self.assertEqual(result['result'],'scan-not-completed')
                    self.assertFalse((output/'image.ppm').exists())
                    continue
                expected = b'P6\n3 2\n255\naA1bB2cC3dD4eE5fF6'
                self.assertEqual((output/'image.ppm').read_bytes(),expected)
                self.assertEqual(result['rows']['padding_bytes'],6)
                checked = verify(output,encoded(result),b'',0,result['plan'],expected_ids=(os.geteuid(),os.getegid()))
                self.assertEqual(checked['ppm_sha256'],hashlib.sha256(expected).hexdigest())

    def test_75_and_300_dpi_full_page_gray_and_600_dpi_offset_crop(self):
        template = settings()
        full = ScanRect(0, 0, 1169, 826)
        crop = ScanRect(100, 100, 300, 300)
        cases = ((75, full, 620, 877), (300, full, 2478, 3507), (600, crop, 1200, 1200))
        for dpi, rect, width, height in cases:
            with self.subTest(dpi=dpi):
                output = self.output.parent / f'gray-{dpi}'
                clock = ManualClock()
                requested = flatbed_settings(template, rect, dpi=dpi)
                stride = width + 2
                row = (bytes(range(256)) * 10)[:width]
                events = stream(())
                events[3] = frame(9, requested.to_wire())
                header = ImageDataHeader((6,99,77,1,width,stride)).to_wire()
                events[6:6] = [frame(5, header + (row + b'XY') * min(120, height-y)) for y in range(0,height,120)]
                backends = iter((RecordedBackend(clock, incoming=frame(6,template.to_wire()).to_wire()),
                                 RecordedBackend(clock, incoming=b''.join(event.to_wire() for event in events))))
                result = run(output,template.to_wire(),rect,lambda:next(backends),clock=clock,
                             expected_width=width,expected_rows=height,dpi=dpi)
                self.assertEqual(result['plan']['resolution_dpi'], dpi)
                self.assertEqual((output/'requested-settings.bin').read_bytes(), requested.to_wire())
                self.assertEqual(result['rows']['padding_bytes'], 2*height)
                checked = verify(output,encoded(result),b'',0,result['plan'],expected_ids=(os.geteuid(),os.getegid()))
                self.assertEqual((checked['width'],checked['height']), (width,height))
                expected = f'P5\n{width} {height}\n255\n'.encode() + row * height
                self.assertEqual(checked['pgm_sha256'], hashlib.sha256(expected).hexdigest())

    def test_300_dpi_a4_color_preserves_full_source_and_ppm(self):
        output = self.output.parent / 'a4-color'
        clock = ManualClock()
        template = settings()
        rect = ScanRect(0, 0, 1169, 826)
        requested = flatbed_settings(template,rect,'RGB8',dpi=300)
        width, height, stride = 2478, 3507, 2480
        blue, red, green = (bytes((value,))*width + b'XY' for value in (7, 17, 29))
        row = blue+red+green
        events = stream(())
        events[3] = frame(9, requested.to_wire())
        header = ImageDataHeader((10,99,77,1,width,stride)).to_wire()
        events[6:6] = [frame(5,header+row*min(24,height-y)) for y in range(0,height,24)]
        backends = iter((RecordedBackend(clock,incoming=frame(6,template.to_wire()).to_wire()),
                         RecordedBackend(clock,incoming=b''.join(event.to_wire() for event in events))))
        del events
        result = run(output,template.to_wire(),rect,lambda:next(backends),clock=clock,
                     expected_width=width,expected_rows=height,mode='RGB8',dpi=300)
        del backends
        self.assertEqual((result['width'],result['height']), (width,height))
        self.assertEqual(result['rows']['padding_bytes'], 6*height)
        self.assertGreater((output/'image.ppm').stat().st_size,16*1024*1024)
        self.assertGreater(sum(file.stat().st_size for file in output.iterdir()),64*1024*1024)
        checked = verify(output,encoded(result),b'',0,result['plan'],expected_ids=(os.geteuid(),os.getegid()))
        expected = hashlib.sha256(f'P6\n{width} {height}\n255\n'.encode())
        rgb = bytes((17,29,7))*width
        for _ in range(height):
            expected.update(rgb)
        self.assertEqual(checked['ppm_sha256'], expected.hexdigest())

    def test_wrong_wait_or_stderr_does_not_acquire_restore_classification(self):
        for wait,stderr in ((2,b''),(130,b''),(0,b'error')):
            with self.assertRaises(ValueError):self.assess(wait,stderr)

    def test_pgm_receipt_binds_contents_and_file_version(self):
        verify_pixels=scan_capture_verify.verify_pixels

        def replace_image(*args,**kwargs):
            original=self.output/'image.pgm'
            replacement=self.output/'replacement'
            replacement.write_bytes(original.read_bytes())
            replacement.chmod(0o600)
            replacement.replace(original)
            return verify_pixels(*args,**kwargs)

        with self.subTest('same bytes in another inode'):
            with patch.object(scan_capture_verify,'verify_pixels',side_effect=replace_image):
                with self.assertRaisesRegex(ValueError,'private file changed while reading'):
                    self.assess()
        with self.subTest('changed pixels in rehashed receipt'):
            data=(self.output/'image.pgm').read_bytes()[:-1]+b'Z';(self.output/'image.pgm').write_bytes(data)
            result=json.loads((self.output/'result.json').read_bytes());result['pgm_sha256']=hashlib.sha256(data).hexdigest()
            (self.output/'result.json').write_bytes(encoded(result));self.external.update(result);self.reseal()
            with self.assertRaisesRegex(ValueError,'PGM'):self.assess()

    def test_native_input_cannot_disagree_with_saved_frames_even_after_rehash(self):
        path=sorted(self.output.glob('capture-native-*.bin'))[-1];data=path.read_bytes();path.write_bytes(data[:-1]+bytes([data[-1]^1]))
        self.reseal()
        with self.assertRaisesRegex(ValueError,'native IN'):self.assess()

    def test_reported_geometry_must_match_the_plan_even_with_valid_receipts(self):
        original = settings().to_wire()
        changed = settings().with_words({0x4c: 99}).to_wire()
        frame_path, = [p for p in self.output.glob('frame-*.bin') if p.read_bytes() == frame(9, original).to_wire()]
        source_path, = [p for p in self.output.glob('capture-native-*.bin') if p.read_bytes() == original]
        frame_path.write_bytes(frame(9, changed).to_wire())
        source_path.write_bytes(changed)
        result = json.loads((self.output/'result.json').read_bytes())
        result['reported_settings_sha256'] = hashlib.sha256(changed).hexdigest()
        (self.output/'result.json').write_bytes(encoded(result))
        self.external.update(result)
        self.reseal()
        with self.assertRaisesRegex(ValueError, 'observed scan settings differ'):self.assess()

    def test_missing_native_close_does_not_become_normal(self):
        events=[json.loads(line) for line in (self.output/'events.jsonl').read_bytes().splitlines()]
        events=[e for e in events if not(e['event']=='native-return' and e['context']=='capture' and e['operation']=='close')]
        for i,e in enumerate(events):e['sequence']=i
        (self.output/'events.jsonl').write_bytes(b''.join(encoded(e) for e in events));self.reseal()
        with self.assertRaisesRegex(ValueError,'lifecycle'):self.assess()

    def test_declared_unsettled_state_cannot_be_restored(self):
        result=json.loads((self.output/'result.json').read_bytes());result['native_pending']=True
        (self.output/'result.json').write_bytes(encoded(result));self.external.update(result);self.reseal()
        with self.assertRaisesRegex(ValueError,'closed scan'):self.assess()

    def test_known_complete_settings_change_can_close_without_taking_scan_lock(self):
        output=self.output.parent/'changed';clock=ManualClock();template=settings().to_wire()
        changed=settings().with_words({0x20:1}).to_wire()
        backend=RecordedBackend(clock,incoming=frame(6,changed).to_wire())
        result=run(output,template,ScanRect(0,0,100,100),lambda:backend,clock=clock,expected_width=3,expected_rows=2)
        checked=verify(output,encoded(result),b'',2,result['plan'],expected_ids=(os.geteuid(),os.getegid()))
        self.assertEqual(checked['classification'],'known-settings-changed-before-lock')
        self.assertFalse(result['scan_may_have_started']);self.assertNotIn('image.pgm',list(p.name for p in output.iterdir()))

    def test_cancel_after_settings_requires_closed_get_and_no_scan_context(self):
        self.output=self.output.parent/'cancelled-after-settings'
        template=settings().to_wire();clock=ManualClock()
        backend=RecordedBackend(clock,incoming=frame(6,template).to_wire())
        self.external=run(self.output,template,ScanRect(0,0,100,100),lambda:backend,clock=clock,
                          stop=lambda:bool(backend.events))
        self.plan=self.external['plan']
        self.assertEqual(self.assess(130)['classification'],'known-scan-cancelled')
        with self.assertRaisesRegex(ValueError,'completion or cleanup'):
            self.assess(2)
        path=self.output/'events.jsonl'
        events=[json.loads(line) for line in path.read_bytes().splitlines()]
        cancellation,=(event for event in events if event['event']=='cancelled-after-settings')
        cancellation['event']='scan-channel-open-intent'
        path.write_bytes(b''.join(encoded(event) for event in events))
        self.reseal()
        with self.assertRaisesRegex(ValueError,'cancel after known settings close'):
            self.assess(130)

    def test_active_cancel_requires_ack_or_abort_before_release(self):
        for response in (3,4):
            with self.subTest(response=response):
                self.output=self.output.parent/f'cancel-active-{response}'
                clock=ManualClock()
                template=settings().to_wire()
                scanning=stream(())[:6]
                frames=scanning+[frame(response),frame(1)]
                scan_offset=sum(len(entry.to_wire()) for entry in scanning)
                backend=RecordedBackend(clock,incoming=b''.join(entry.to_wire() for entry in frames))
                backends=iter((RecordedBackend(clock,incoming=frame(6,template).to_wire()),backend))
                self.external=run(self.output,template,ScanRect(0,0,100,100),lambda:next(backends),
                                  clock=clock,stop=lambda:backend.offset>=scan_offset)
                self.plan=self.external['plan']
                self.assertEqual(self.assess(130)['classification'],'known-scan-cancelled')
                # Preserve matching native and framed streams, but remove the device's cancellation reply.
                original=frame(response).to_wire()
                replacement=frame(12).to_wire()
                for prefix in ('capture-native-','frame-'):
                    leaf,=(path for path in self.output.glob(prefix+'*.bin') if path.read_bytes()==original)
                    leaf.write_bytes(replacement)
                self.reseal()
                with self.assertRaisesRegex(ValueError,'active cancellation lacks device confirmation'):
                    self.assess(130)

    def test_cancel_while_start_ack_is_pending_can_use_terminal_event(self):
        for terminal in (4,12):
            with self.subTest(terminal=terminal):
                output=self.output.parent/f'late-start-ack-{terminal}'
                clock=ManualClock()
                template=settings().to_wire()
                frames=[frame(op) for op in (0,7,terminal,2,1)]
                backend=RecordedBackend(clock,incoming=b''.join(entry.to_wire() for entry in frames))
                backends=iter((RecordedBackend(clock,incoming=frame(6,template).to_wire()),backend))
                start=struct.pack('>8I',0x41535001,2,0,0,0,0,0,0)
                result=run(output,template,ScanRect(0,0,100,100),lambda:next(backends),clock=clock,
                           stop=lambda:any(event[:2]==('write',start) for event in backend.events))
                ids=(os.geteuid(),os.getegid())
                self.assertEqual(verify(output,encoded(result),b'',130,result['plan'],expected_ids=ids)
                                 ['classification'],'known-scan-cancelled')

    def test_early_scan_cancellation_preserves_known_release_paths(self):
        for controls in ((),(0,1),(0,7,1)):
            with self.subTest(controls=controls):
                output=self.output.parent/f'early-cancel-{len(controls)}'
                clock=ManualClock()
                template=settings().to_wire()
                frames=[frame(op) for op in controls]
                backend=RecordedBackend(clock,incoming=b''.join(entry.to_wire() for entry in frames))
                backends=iter((RecordedBackend(clock,incoming=frame(6,template).to_wire()),backend))
                writes=0 if not controls else 1 if len(controls)==2 else 3
                result=run(output,template,ScanRect(0,0,100,100),lambda:next(backends),clock=clock,
                           stop=lambda:bool(backend.events) and
                           sum(event[0]=='write' for event in backend.events)>=writes)
                ids=(os.geteuid(),os.getegid())
                self.assertEqual(verify(output,encoded(result),b'',130,result['plan'],expected_ids=ids)
                                 ['classification'],'known-scan-cancelled')

    def test_rejected_image_requires_a_confirmed_cancel_and_release(self):
        for response,released in ((3,True),(4,True),(3,False),(None,False)):
            with self.subTest(response=response,released=released):
                output=self.output.parent/f'rejected-{response}-{released}'
                clock=ManualClock()
                template=settings()
                frames=stream(())[:4]
                frames[3]=frame(9,template.with_words({0x4c:99}).to_wire())
                if response is not None:
                    frames.append(frame(response))
                if released:
                    frames.append(frame(1))
                backends=iter((RecordedBackend(clock,incoming=frame(6,template.to_wire()).to_wire()),
                               RecordedBackend(clock,incoming=b''.join(entry.to_wire() for entry in frames))))
                result=run(output,template.to_wire(),ScanRect(0,0,100,100),lambda:next(backends),clock=clock)
                self.assertFalse((output/'image.pgm').exists())
                self.assertFalse(result['protocol_complete'])
                events=map(json.loads,(output/'events.jsonl').read_bytes().splitlines())
                commands=[event['operation'] for event in events if event['event']=='command-intent']
                self.assertEqual(commands,[0,7,2,3]+([1] if response is not None else []))
                args=(output,encoded(result),b'',2,result['plan'])
                ids=(os.geteuid(),os.getegid())
                if not released:
                    self.assertEqual(result['result'],'scan-not-completed')
                    with self.assertRaisesRegex(ValueError,'closed scan'):
                        verify(*args,expected_ids=ids)
                else:
                    self.assertEqual(result['result'],'scan-rejected-and-closed')
                    self.assertEqual(verify(*args,expected_ids=ids)['classification'],'known-scan-rejected')


class Gray1200Qualification(unittest.TestCase):
    def setUp(self):
        directory=tempfile.TemporaryDirectory();self.addCleanup(directory.cleanup)
        self.output=Path(directory.name)/'gray1200'
        self.rect=ScanRect(*CONFIGURE_1200_RECT)
        self.template=settings()
        self.clock=ManualClock()

    def capture(self,events,authorize_start=lambda:None,query=None):
        get=frame(6,(query or self.template).to_wire()).to_wire()
        backends=iter((RecordedBackend(self.clock,incoming=get),
                       RecordedBackend(self.clock,incoming=b''.join(event.to_wire() for event in events))))
        return run(self.output,self.template.to_wire(),self.rect,lambda:next(backends),clock=self.clock,
                   mode='Gray8',dpi=1200,profile=CAPTURE_1200,authorize_start=authorize_start)

    def assess(self,result,wait):
        return verify(self.output,encoded(result),b'',wait,result['plan'],expected_ids=(os.geteuid(),os.getegid()))

    def test_exact_roi_pixel_stride_and_release(self):
        width,rows,stride=1196,1200,1216
        raster=bytes((x*7)%256 for x in range(width))
        source=(raster+b'\xcd'*(stride-width))*rows
        events=stream(())
        requested=flatbed_settings(self.template,self.rect,'Gray8',dpi=1200,profile=CAPTURE_1200)
        events[3]=frame(9,requested.to_wire())
        image=ImageDataHeader((6,99,77,1,width,stride)).to_wire()
        events[6:6]=[frame(5,image+source[i:i+65009]) for i in range(0,len(source),65009)]
        authorization=[]
        result=self.capture(events,lambda:authorization.append(True),query=requested)
        self.assertEqual(authorization,[True])
        checked=self.assess(result,0)
        self.assertEqual(checked['classification'],'known-scan-normal')
        self.assertEqual((checked['width'],checked['height']),(width,rows))
        self.assertEqual(result['rows']['padding_bytes'],(stride-width)*rows)
        expected=f'P5\n{width} {rows}\n255\n'.encode()+raster*rows
        self.assertEqual((self.output/'image.pgm').read_bytes(),expected)

    def test_stride_or_width_over_limit_cancels_and_releases(self):
        for width,stride in ((1281,1284),(1200,1537)):
            with self.subTest(width=width,stride=stride):
                self.output=self.output.with_name(f'gray1200-{stride}')
                requested=flatbed_settings(self.template,self.rect,'Gray8',dpi=1200,profile=CAPTURE_1200)
                header=ImageDataHeader((6,99,77,1,width,stride)).to_wire()
                events=[frame(0),frame(7),frame(2),frame(9,requested.to_wire()),frame(10),frame(11),
                        frame(5,header+b'x'*stride),frame(4),frame(1)]
                result=self.capture(events)
                self.assertEqual(self.assess(result,2)['classification'],'known-scan-rejected')
                self.assertFalse((self.output/'image.pgm').exists())

    def test_missing_receipt_wrong_roi_and_changed_start_authority(self):
        with self.assertRaisesRegex(ValueError,'independent configuration receipt'):
            self.capture([],None)
        self.assertFalse(self.output.exists())
        for mode,dpi,rect in (('RGB8',1200,self.rect),('Gray8',600,self.rect),
                              ('Gray8',1200,ScanRect(100,100,300,300))):
            with self.subTest(mode=mode,dpi=dpi,rect=rect), self.assertRaisesRegex(ValueError,'fixed Gray8 one-inch ROI'):
                flatbed_settings(self.template,rect,mode,dpi=dpi,profile=CAPTURE_1200)
        def revoked():raise ValueError('boot changed')
        result=self.capture([frame(0),frame(7),frame(1)],revoked)
        self.assertEqual(self.assess(result,130)['classification'],'known-scan-cancelled')
        self.assertFalse(result['scan_may_have_started'])

    def test_root_receipt_rejects_different_boot_device_settings_or_owner(self):
        capture=dict(template_sha256='a'*64,settings_sha256='b'*64)
        scope=('c'*32,5,(1,2,3,4),'d'*64,capture)
        raw=scan_capture_package.qualification(*scope)
        metadata=SimpleNamespace(st_mode=0o100400,st_uid=0,st_gid=0,st_nlink=1,st_size=len(raw))
        files=SimpleNamespace(fstat=lambda fd:metadata,pread=lambda fd,n,offset:raw)
        with patch.object(scan_capture_package,'os',files):
            scan_capture_package.require_qualification(3,*scope)
            for position,value in ((0,'e'*32),(1,6),(2,(1,3,3,4)),(3,'e'*64),
                                   (4,dict(capture,settings_sha256='e'*64))):
                with self.subTest(position=position):
                    different=list(scope);different[position]=value
                    with self.assertRaisesRegex(ValueError,'this boot, USB node and exact settings'):
                        scan_capture_package.require_qualification(3,*different)
            metadata.st_uid=1000
            with self.assertRaisesRegex(ValueError,'root-owned'):
                scan_capture_package.require_qualification(3,*scope)


if __name__=='__main__':unittest.main()
