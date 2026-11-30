import unittest
from driver_reimplementation.scanner_capture import SinglePageCapture,CaptureFault,gray150_settings
from driver_reimplementation.scanner_settings import ScanJobSettings,ScanRect
from driver_reimplementation.scanner_wire import Frame,WireHeader,ImageDataHeader,MAGIC
from driver_reimplementation.scanner_transport_simulation import ScriptedBackend,ManualClock
from driver_reimplementation.scanner_transport import WriteResult
from driver_reimplementation.scanner_session import Phase


def settings():
    words=[24,6,6,600,1,1,1,1,0,0,8,0,0,0,0,2,0,0,1100,850,0,0,1500,850,1]
    return gray150_settings(ScanJobSettings(tuple(words)),ScanRect(0,0,100,100))


def frame(op,payload=b''):
    return Frame(WireHeader((MAGIC,op,11,22,0,len(payload),33,44)),payload)


def stream(chunks):
    s=settings()
    frames=[frame(0),frame(7),frame(2),frame(9,s.to_wire()),frame(10),frame(11)]
    frames += [frame(5,ImageDataHeader((6,99,77,1,3,4)).to_wire()+data) for data in chunks]
    return frames+[frame(14),frame(13),frame(12),frame(1)]


class Capture(unittest.TestCase):
    def make(self,chunks=(b'abcXde',b'fY'),expected_rows=2,writes=(),expected_width=3):
        clock=ManualClock();frames=stream(chunks)
        backend=ScriptedBackend(clock,incoming=b''.join(f.to_wire() for f in frames),read_sizes=[1,3,0,7]*1000,writes=writes)
        capture=SinglePageCapture(settings(),backend,clock,expected_rows=expected_rows,expected_width=expected_width);capture.begin()
        return capture,backend,frames

    def drive(self,capture):
        for _ in range(100):
            event=capture.step()
            if event=='local-close':return capture.result()
        self.fail('Finite model did not finish')

    def test_gray_rows_protocol_release_and_pgm_preserve_source(self):
        capture,backend,frames=self.make();result=self.drive(capture)
        self.assertEqual((result.width,result.height,result.pixels),(3,2,b'abcdef'))
        self.assertEqual(result.pgm(),b'P5\n3 2\n255\nabcdef')
        self.assertEqual(result.rows.input_bytes,8);self.assertEqual(result.rows.padding_bytes,2)
        self.assertEqual(result.frames,tuple(frames));self.assertEqual(result.frames[6].image().header.words[1:3],(99,77))
        self.assertEqual([c.frame.header.operation for c in result.commands],[0,7,2,1])
        self.assertTrue(all(c.receipt is not None for c in result.commands))
        writes=[event[1] for event in backend.events if event[0]=='write']
        self.assertEqual([len(data) for data in writes],[32,32,100,32,32])
        self.assertEqual(writes[2],settings().to_wire())
        self.assertEqual(capture.step(),'finished');self.assertEqual(capture.result(),result)

    def test_no_result_before_local_close(self):
        capture,_,_=self.make()
        while capture.state.phase!=Phase.DONE:capture.step()
        with self.assertRaises(RuntimeError):capture.result()
        self.assertEqual(capture.step(),'local-close');self.assertEqual(capture.result().height,2)

    def test_external_frame_and_row_sinks_do_not_require_retained_images(self):
        frames=stream((b'abcXde',b'fY'))
        clock=ManualClock()
        backend=ScriptedBackend(clock,incoming=b''.join(f.to_wire() for f in frames))
        observations=[];rows=[]
        capture=SinglePageCapture(settings(),backend,clock,expected_rows=2,expected_width=3,
                                  frame_sink=observations.append,row_sink=rows.append)
        capture.begin()
        while capture.step()!='local-close':
            pass
        self.assertEqual(capture.completed_geometry(),(3,2))
        self.assertEqual(observations,frames)
        self.assertEqual(rows,[b'abc',b'def'])
        self.assertEqual((capture.frames,capture.pixel_rows),([],[]))
        with self.assertRaisesRegex(RuntimeError,'external frame or row storage'):
            capture.result()

    def test_missing_source_byte_does_not_get_padded(self):
        capture,_,_=self.make((b'abcXdef',))
        with self.assertRaises(CaptureFault):self.drive(capture)
        self.assertEqual(capture.pixel_rows,[b'abc']);self.assertEqual(capture.assembler.pending_source[6],b'def')
        self.assertEqual(b''.join(f.image().data for f in capture.frames if f.header.operation==5),b'abcXdef')
        with self.assertRaises(RuntimeError):capture.result()

    def test_extra_or_missing_whole_rows_do_not_get_cropped(self):
        for data,expected in ((b'abcXdefYghiZ',2),(b'abcXdefY',3)):
            capture,_,_=self.make((data,),expected)
            with self.assertRaises(CaptureFault):self.drive(capture)
            self.assertEqual(b''.join(capture.pixel_rows),b'abcdefghi' if len(data)==12 else b'abcdef')
        capture,_,_=self.make(expected_width=4)
        with self.assertRaises(CaptureFault):self.drive(capture)
        self.assertFalse(capture.pixel_rows)

    def test_partial_set_payload_does_not_start_or_resend(self):
        capture,backend,_=self.make(writes=(WriteResult(32),WriteResult(32),WriteResult(99)))
        with self.assertRaises(Exception):self.drive(capture)
        self.assertEqual([c.frame.header.operation for c in capture.commands],[0,7])
        self.assertEqual(len([e for e in backend.events if e[0]=='write']),3)
        self.assertIsNone(capture.commands[-1].receipt)

    def test_template_preserves_unknown_words_and_rejects_adf_or_unbounded_roi(self):
        s=settings();self.assertEqual(s.word_at(0),24);self.assertEqual(s.resolution_dpi,150)
        for rect in (ScanRect(0,0,1170,100),ScanRect(0,0,100,851),ScanRect(10,0,0,10)):
            with self.assertRaises(ValueError):gray150_settings(s,rect)
        with self.assertRaises(ValueError):gray150_settings(s.with_words({0x38:256}),ScanRect(0,0,100,100))


if __name__=='__main__':unittest.main()
