"""Device copies, whole-document collation and offline job export."""
from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest
from driver_reimplementation.print_copies import build_copies_job,MAX_COPIES
from driver_reimplementation.print_job import build_job,RasterPage,PROLOGUE,TWO_LINE_TP
from driver_reimplementation.print_zjs import MonoPage,decode_stream,START_PAGE,UIntItem,WireFault
from driver_reimplementation.print_input import prepare_job
from driver_reimplementation.print_render import RenderPlan
from driver_reimplementation.print_export import export_bundle,main


def page():return RasterPage(MonoPage(32,2,600,600,9,7,0,0),b'\x80\0\0\0\0\x40\0\0',128,TWO_LINE_TP)


class Copies(unittest.TestCase):
    def test_one_copy_is_byte_identical_to_existing_builder(self):
        pages=(page(),page());self.assertEqual(build_copies_job(pages,copies=1,max_job_bytes=4096),build_job(pages,max_job_bytes=4096))
    def test_every_copy_field_and_all_other_bytes_survive(self):
        pages=(page(),page());before=decode_stream(build_job(pages,max_job_bytes=4096)[len(PROLOGUE):])
        for copies in (2,3,99,MAX_COPIES):
            after=decode_stream(build_copies_job(pages,copies=copies,max_job_bytes=4096)[len(PROLOGUE):])
            self.assertEqual(len(before),len(after))
            for a,b in zip(before,after):
                if a.kind==START_PAGE:
                    self.assertEqual([i.value for i in b.items if i.identifier==4],[copies])
                    self.assertEqual([i for i in a.items if i.identifier!=4],[i for i in b.items if i.identifier!=4])
                    self.assertEqual(a.data,b.data)
                else:self.assertEqual(a,b)
    def test_invalid_copies_and_budget_fail_without_partial_return(self):
        for copies in (0,-1,True,2.0,'2',None,MAX_COPIES+1):
            with self.assertRaises(WireFault):build_copies_job((page(),),copies=copies,max_job_bytes=4096)
        data=build_copies_job((page(),),copies=2,max_job_bytes=4096)
        self.assertEqual(data,build_copies_job((page(),),copies=2,max_job_bytes=len(data)))
        with self.assertRaises(WireFault):build_copies_job((page(),),copies=2,max_job_bytes=len(data)-1)
    def test_pgm_preparation_and_manifest_expose_requested_device_copies(self):
        p=page();plan=RenderPlan(0,False,0,0,'threshold',128,0,0)
        prepared=prepare_job((b'P5\n1 1\n255\n\0',),p.settings,plan,stripe_height=128,codec=TWO_LINE_TP,max_job_bytes=4096,copies=2)
        self.assertEqual(prepared.copies,2)
        with tempfile.TemporaryDirectory() as d:
            manifest=export_bundle(prepared,Path(d)/'bundle')
            self.assertEqual(manifest['device_copies_per_page'],2);self.assertFalse(manifest['transport_attempted'])
            self.assertEqual(manifest['requested_copy_order'],'uncollated-per-page')
    def test_offline_cli_copies_option_reaches_device_field(self):
        with tempfile.TemporaryDirectory() as d:
            source=Path(d)/'input.pgm';source.write_bytes(b'P5\n1 1\n255\n\0');target=Path(d)/'bundle'
            args=[str(source),'--output-dir',str(target),'--width','32','--height','2','--resolution-x','600','--resolution-y','600',
                '--paper','9','--source','7','--media','0','--toner-save','0','--codec',TWO_LINE_TP,'--stripe-height','128',
                '--method','threshold','--threshold','128','--copies','2']
            self.assertEqual(main(args),0)
            pages=[c for c in decode_stream((target/'offline-only.job').read_bytes()[len(PROLOGUE):]) if c.kind==START_PAGE]
            self.assertEqual([i.value for i in pages[0].items if i.identifier==4],[2])

    def test_collate_repeats_the_complete_page_sequence_and_honors_exact_budget(self):
        pages=tuple(replace(page(),bitmap=bytes([dot])+bytes(7)) for dot in (128,64,32))
        expected=build_job(pages*2,max_job_bytes=4096)
        self.assertEqual(build_copies_job(pages,copies=2,max_job_bytes=len(expected),collate=True),expected)
        self.assertEqual(build_copies_job(pages,copies=1,max_job_bytes=4096,collate=True),build_job(pages,max_job_bytes=4096))
        with self.assertRaises(WireFault):
            build_copies_job(pages,copies=2,max_job_bytes=len(expected)-1,collate=True)
        with self.assertRaises(WireFault):
            build_copies_job(pages,copies=MAX_COPIES,max_job_bytes=16*1024*1024,collate=True)
        with self.assertRaises(WireFault):
            build_copies_job(pages,copies=2,max_job_bytes=4096,collate=1)

    def test_collated_cli_records_logical_inputs_and_one_copy_per_output_page(self):
        with tempfile.TemporaryDirectory() as d:
            sources=[]
            for index,samples in enumerate((b'\0\xff',b'\xff\0',b'\0\0')):
                source=Path(d)/f'{index}.pgm';source.write_bytes(b'P5\n2 1\n255\n'+samples)
                sources.append(str(source))
            target=Path(d)/'collated'
            args=sources+['--output-dir',str(target),'--width','32','--height','2','--resolution-x','600',
                          '--resolution-y','600','--paper','9','--source','7','--media','0','--toner-save','0',
                          '--codec',TWO_LINE_TP,'--stripe-height','128','--method','threshold','--threshold','128',
                          '--copies','2','--collate']
            self.assertEqual(main(args),0)
            manifest=json.loads((target/'manifest.json').read_bytes())
            self.assertEqual(len(manifest['pages']),3)
            self.assertEqual(manifest['requested_copy_order'],'collated-document')
            self.assertEqual(manifest['collated_sets'],2)
            self.assertEqual(manifest['zjs_page_count'],6)
            self.assertEqual(manifest['device_copies_per_page'],1)
            raw=(target/'offline-only.job').read_bytes()
            pages=[c for c in decode_stream(raw[len(PROLOGUE):]) if c.kind==START_PAGE]
            self.assertEqual([[i.value for i in c.items if i.identifier==4] for c in pages],[[1]]*6)


if __name__=='__main__':unittest.main()
