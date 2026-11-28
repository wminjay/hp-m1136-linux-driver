"""Test the complete new bound DS path with synthetic APIs, never a scanner."""
from pathlib import Path
import shutil
import hashlib,io,json,struct
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent
STEMS = ('scanner_acquire', 'scanner_capture_win32', 'scanner_usb_win32', 'twain_core', 'twain_scan_settings', 'twain_dib', 'twain_file', 'twain_bmp', 'twain_file_win32', 'twain_capture_win32', 'twain_resample', 'twain_color', 'scan_contrast', 'twain_palette_win32', 'scan_indexed_frame', 'scan_adaptive', 'scan_indexed', 'twain_events_win32', 'twain_async_win32')
STEMS += ('twain_stream_win32','twain_publication')
STEMS += ('twain_progress_win32',)
STEMS += ('twain_settings_win32','twain_preview','scan_shrink')
STEMS += ('twain_selection',)
STEMS += ('scan_orientation',)
STEMS += ('scan_preview_edit',)
STEMS += ('scan_color_edit',)
STEMS += ('scan_saturation','scan_edit_color')
STEMS += ('scan_edit_pipeline','scan_sharpen','scan_sharpen_indexed')
STEMS += ('scan_preview_sharpen',)
STEMS += ('twain_dimensions',)
STEMS += ('twain_size_edit','twain_number')
STEMS += ('scan_crop',)
STEMS += ('scan_image_list',)
STEMS += ('scan_image_edits',)
CASES = ('normal', 'short-set', 'missing-row', 'pending', 'multiple', 'bad-window', 'default-rgb', 'configured', 'region-gray', 'oversize', 'native-rgb', 'native-gray', 'file-rgb', 'file-gray', 'memory-bw', 'native-bw', 'file-bw', 'bright-gray-memory', 'dark-gray-memory', 'dark-gray-native', 'bright-rgb-file', 'dark-bw-memory', 'bright-bw-native', 'dark-rgb-memory', 'reset-axis', 'unit-regular', 'unit-office', 'unit-path-fail', 'unit-path-long', 'unit-explicit')
CASES+=('stream-new-page','stream-coalesced','stream-two-pages')

CASES += tuple('high-'+pixel+'-'+str(dpi)+'-'+xfer+suffix for pixel in ('bw','gray','rgb') for dpi in (2400,4800,9600,19200) for xfer in ('native','file','memory') for suffix in ('','-bright','-dark'))
CASES += tuple('high-rgb-19200-memory-'+failure for failure in ('oversize','alloc','observed'))

CASES += tuple('edit-'+pixel+'-'+str(dpi)+'-'+xfer+'-'+contrast for pixel in ('bw','gray','rgb') for dpi in (150,2400,4800,9600,19200) for xfer in ('native','file','memory') for contrast in ('pos','neg'))
CASES += tuple('edit-'+pixel+'-4800-'+xfer+'-neg-bright' for pixel in ('bw','gray','rgb') for xfer in ('native','file','memory'))

CASES += tuple('indexed-'+str(i)+'-'+str(xfer) for i in range(51) for xfer in range(3))
CASES += ('indexed-bad-system','indexed-alloc','indexed-observed')
CASES += tuple('handle-indexed-'+str(i)+'-2' for i in range(51))
CASES += ('handle-normal','handle-dark-rgb-memory','handle-memory-bw')
CASES += ('progress-cancel-click','progress-cancel-key','progress-hidden')
CASES += ('progress-create-reentry',)
UI_CASES=tuple('ui-'+job+'-'+pixel for job in ('preview','final') for pixel in ('rgb','gray','bw','indexed'))
UI_CASES+=('ui-auto-rgb','ui-ctrl-rgb','ui-stale-rgb','ui-idle-cancel','ui-view-alloc','ui-free-fail','ui-destroy-fail','ui-module-fail','ui-module-dirty','ui-create-fail','ui-create-dirty')
UI_CASES+=('ui-post-fail','ui-cancel-queued','ui-invalid-settings','ui-cancel-acquiring','ui-free-paint','ui-ncdestroy-missing','ui-wrong-thread')
UI_CASES+=tuple('ui-list-'+case+'-'+pixel for case in ('reset','master-fail') for pixel in ('gray','rgb'))
UI_CASES+=tuple('ui-selection-'+name for name in ('dimensions','invalid','truncated','resize','move','escape','event-escape','capture-lost','capture-fail','reset','scan','close-drag','subclass-fail','remove-fail','child-ncdestroy-missing','stale','supersede','cancel-mode','focus-lost','resize-window','lost-button'))
UI_ORIENTATION_CASES=tuple(f'ui-orientation-{flag}-{job}-{pixel}' for pixel in ('rgb','gray','bw','indexed') for flag in range(8) for job in ('preview','final'))
UI_ORIENTATION_CASES+=tuple('ui-orientation-'+case for case in ('sequence','ratio','rotate-drag','pending-block','no-preview','preview-again','memory-fail','cleanup-fail','viewport-fail','thin'))
UI_CASES+=UI_ORIENTATION_CASES
CASES+=UI_CASES
ORIENTATION_CASES=tuple(f'orient-{pixel}-{flag}-{xfer}-{high}' for pixel in range(4) for flag in range(8) for xfer in range(3) for high in range(2))
CASES+=ORIENTATION_CASES+('orient-alloc','orient-free','orient-preflight')
UI_LIVE_IMAGES=tuple(f'ui-live-{flag}-{level}-{pixel}' for pixel in ('bw','gray','rgb','indexed') for flag in range(8) for level in range(4))
UI_LIVE_CASES=UI_LIVE_IMAGES+tuple('ui-live-'+case for case in ('sequence-rgb','sequence-gray','sequence-bw','sequence-indexed','initial-rgb','initial-gray','initial-bw','initial-indexed','final-rgb','final-gray','final-bw','final-indexed','type-rgb','coalesced-rgb','stale-rgb','invalid-rgb','no-preview-rgb','memory-fail-rgb','cleanup-fail-rgb','cancel-queued-rgb'))
UI_CASES+=UI_LIVE_CASES
CASES+=UI_LIVE_CASES
COLOR_CASES=tuple(f'color-{pixel}-{flag}-{xfer}-{high}-{variant}' for pixel in range(4) for flag in (0,1,5) for xfer in range(3) for high in range(2) for variant in range(3))
CASES+=COLOR_CASES
COLOR_UI_IMAGES=tuple(f'ui-color-{flag}-{variant}-{pixel}' for pixel in ('bw','gray','rgb','indexed') for flag in (0,1,5) for variant in range(3))
COLOR_UI_CASES=COLOR_UI_IMAGES+('ui-color-reset-rgb','ui-color-type-rgb')
CASES+=COLOR_UI_CASES
UI_CASES+=COLOR_UI_CASES
GRAY_PALETTE_CASES=tuple(f'graypal-{xfer}-{high}-{invert}-{level}' for xfer in range(3) for high in range(2) for invert in range(2) for level in range(6))
CASES+=GRAY_PALETTE_CASES
SATURATION_CASES=tuple(f'sat-{pixel}-{xfer}-{high}-{order}' for pixel in range(4) for xfer in range(3) for high in range(2) for order in range(4))
SATURATION_UI_IMAGES=tuple(f'ui-sat-{order}-{pixel}' for pixel in ('rgb','indexed') for order in range(4))
SATURATION_UI_CASES=SATURATION_UI_IMAGES+tuple(f'ui-sat-{kind}-{pixel}' for pixel in ('rgb','indexed') for kind in ('reset','type','invalid'))
CASES+=SATURATION_CASES+SATURATION_UI_CASES
UI_CASES+=SATURATION_UI_CASES
PIPELINE_CASES=tuple(f'pipe-{pixel}-{xfer}-{high}-{order}' for pixel in range(4) for xfer in range(3) for high in range(2) for order in range(4))
PIPELINE_UI_IMAGES=tuple(f'ui-pipe-{order}-{pixel}' for pixel in ('bw','gray','rgb','indexed') for order in range(4))
PIPELINE_UI_CASES=PIPELINE_UI_IMAGES+('ui-pipe-reset-rgb','ui-pipe-invalid-gray','ui-pipe-type-rgb')
PORTRAIT_UI_IMAGES=tuple(f'ui-pipe-{order}-portrait-{pixel}' for pixel in ('bw','gray','rgb','indexed') for order in range(4))
PIPELINE_UI_CASES+=PORTRAIT_UI_IMAGES
CASES+=PIPELINE_CASES+PIPELINE_UI_CASES
SCALE_CASES=tuple(f'scale-{pixel}-{xfer}-{high}-{percent}-{order}' for pixel in range(4) for xfer in range(3) for high in range(2) for percent in (33,50,67,100,150,200,600) for order in range(2))
CASES+=SCALE_CASES
SCALE_UI_CASES=tuple('ui-scale-'+job+'-'+pixel for job in ('preview','final') for pixel in ('bw','gray','rgb','indexed'))
CASES+=SCALE_UI_CASES
UI_CASES+=SCALE_UI_CASES
DIMENSION_UI_CASES=tuple('ui-dimensions-'+shape+'-'+pixel for shape in ('normal','edge') for pixel in ('bw','gray','rgb','indexed'))
CASES+=DIMENSION_UI_CASES
UI_CASES+=DIMENSION_UI_CASES
SIZE_UI_CASES=tuple(f'ui-size-{flag}-{unit}-{axis}-{lock}-{pixel}' for pixel in ('bw','gray','rgb','indexed') for flag in range(8) for unit in range(4) for axis in range(2) for lock in range(2))
SIZE_UI_SPECIAL=tuple('ui-size-special-'+name+'-gray' for name in ('primary','secondary','aspect','tolerance','negative','unicode','long','deferred','before-rotate','preview-reject','reset','coalesced','deferred-rotate'))
SIZE_UI_SPECIAL+=tuple('ui-size-special-numeric-frame-'+pixel for pixel in ('gray','rgb'))
SIZE_UI_SPECIAL+=tuple('ui-size-special-tolerance-final-'+pixel for pixel in ('bw','gray','rgb','indexed'))
SIZE_UI_SPECIAL+=tuple('ui-size-special-tiny-negative-final-'+pixel for pixel in ('gray','rgb'))
SIZE_UI_SPECIAL+=('ui-size-special-reopen-negative-gray',)
CASES+=SIZE_UI_CASES+SIZE_UI_SPECIAL
UI_CASES+=SIZE_UI_CASES+SIZE_UI_SPECIAL
UI_CASES+=PIPELINE_UI_CASES
CROP_UI_CASES=tuple(f'ui-crop-{shape}-{flag}-{pixel}' for shape in ('wide','tall') for flag in range(8) for pixel in ('bw','gray','rgb','indexed'))
UI_CASES+=CROP_UI_CASES
CASES+=CROP_UI_CASES
CROP_HIDDEN_CASES=tuple(f'crop-hidden-{shape}-{pixel}' for shape in ('wide','tall') for pixel in range(4))
CASES+=CROP_HIDDEN_CASES
FITTED_UI_IMAGES=tuple(f'ui-orientation-{flag}-preview-{pixel}' for pixel in ('rgb','gray','bw','indexed') for flag in range(8))+UI_LIVE_IMAGES+COLOR_UI_IMAGES+SATURATION_UI_IMAGES+PIPELINE_UI_IMAGES+PORTRAIT_UI_IMAGES+tuple('ui-preview-'+p for p in ('bw','gray','rgb','indexed'))

def fitted_ui_references():
    here=ROOT/'analysis/reimplementation/twain-preview-sharpen';rows=json.loads((here/'UI-cases.json').read_bytes());wire=(here/'original-UI-vectors.bin').read_bytes();out={}
    for row in rows:
        raw=wire[row['offset']:row['offset']+row['bytes']];assert hashlib.sha256(raw).hexdigest()==row['sha256'];out[row['case']]=raw
    return rows,out

class Bound(unittest.TestCase):
    def test_cropped_preview_reference(self):
        here=ROOT/'analysis/reimplementation/scan-crop';rows=json.loads((here/'UI-cases.json').read_bytes());gold=(here/'original-UI-vectors.bin').read_bytes();self.assertEqual(tuple(r['case'] for r in rows),CROP_UI_CASES)
        with tempfile.TemporaryDirectory(prefix='m1136-crop-window-') as temporary:
            native=ROOT/'driver_reimplementation/native';binary=Path(temporary)/'test';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffp-contract=off','-DSW_TEST_API','-I'+str(native),*[str(native/(s+'.c')) for s in STEMS],str(ROOT/'test_capture_win32.c'),'-o',str(binary)],capture_output=True,timeout=60);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
            for row in rows:
                with self.subTest(case=row['case']):
                    expected=gold[row['offset']:row['offset']+row['bytes']];self.assertEqual(hashlib.sha256(expected).hexdigest(),row['sha256']);r=subprocess.run([str(binary),row['case'],'--dump-ui-layout'],capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,expected)
    def test_size_focus_reference(self):
        here=ROOT/'analysis/reimplementation/twain-size-ui';rows=json.loads((here/'UI-cases.json').read_bytes());gold=(here/'original-UI-vectors.bin').read_bytes();self.assertEqual(tuple(r['case'] for r in rows),SIZE_UI_CASES)
        with tempfile.TemporaryDirectory(prefix='m1136-size-window-') as temporary:
            native=ROOT/'driver_reimplementation/native';binary=Path(temporary)/'test';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffp-contract=off','-DSW_TEST_API','-I'+str(native),*[str(native/(s+'.c')) for s in STEMS],str(ROOT/'test_capture_win32.c'),'-o',str(binary)],capture_output=True,timeout=60);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
            for row in rows:
                with self.subTest(case=row['case']):
                    expected=gold[row['offset']:row['offset']+row['bytes']];self.assertEqual(hashlib.sha256(expected).hexdigest(),row['sha256']);r=subprocess.run([str(binary),row['case'],'--dump-size'],capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,expected)
            for case in SIZE_UI_SPECIAL:
                with self.subTest(case=case):
                    r=subprocess.run([str(binary),case],capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,(case+' bound capture passed; synthetic API only\n').encode())
    def test_dimension_readouts_reference(self):
        here=ROOT/'analysis/reimplementation/twain-size-edit';rows=json.loads((here/'UI-cases.json').read_bytes());wire=(here/'original-UI-vectors.bin').read_bytes();self.assertEqual(tuple(r['case'] for r in rows),DIMENSION_UI_CASES)
        with tempfile.TemporaryDirectory(prefix='m1136-dimension-readouts-') as temporary:
            native=ROOT/'driver_reimplementation/native';binary=Path(temporary)/'test';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffp-contract=off','-DSW_TEST_API','-I'+str(native),*[str(native/(s+'.c')) for s in STEMS],str(ROOT/'test_capture_win32.c'),'-o',str(binary)],capture_output=True,timeout=60);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
            for row in rows:
                with self.subTest(case=row['case']):
                    expected=wire[row['offset']:row['offset']+row['bytes']];self.assertEqual(hashlib.sha256(expected).hexdigest(),row['sha256']);r=subprocess.run([str(binary),row['case'],'--dump-dimensions'],capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,expected)
    def test_output_scale_reference(self):
        here=ROOT/'analysis/reimplementation/twain-output-scale';rows=json.loads((here/'capture-cases.json').read_bytes());wire=(here/'original-capture-vectors.bin').read_bytes();self.assertEqual(tuple(r['case'] for r in rows),SCALE_CASES)
        with tempfile.TemporaryDirectory(prefix='m1136-output-scale-capture-') as temporary:
            native=ROOT/'driver_reimplementation/native';binary=Path(temporary)/'test';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffp-contract=off','-DSW_TEST_API','-I'+str(native),*[str(native/(s+'.c')) for s in STEMS],str(ROOT/'test_capture_win32.c'),'-o',str(binary)],capture_output=True,timeout=60);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
            for row in rows:
                with self.subTest(case=row['case']):
                    expected=wire[row['offset']:row['offset']+row['bytes']];self.assertEqual(hashlib.sha256(expected).hexdigest(),row['sha256']);r=subprocess.run([str(binary),row['case'],'--dump-orientation'],capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,expected)
    def test_fitted_preview_reference(self):
        rows,gold=fitted_ui_references();self.assertEqual(tuple(r['case'] for r in rows),FITTED_UI_IMAGES)
        with tempfile.TemporaryDirectory(prefix='m1136-fitted-preview-') as temporary:
            native=ROOT/'driver_reimplementation/native';binary=Path(temporary)/'test';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffp-contract=off','-DSW_TEST_API','-I'+str(native),*[str(native/(s+'.c')) for s in STEMS],str(ROOT/'test_capture_win32.c'),'-o',str(binary)],capture_output=True,timeout=60);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
            for row in rows:
                with self.subTest(case=row['case']):
                    r=subprocess.run([str(binary),row['case'],'--dump-ui-layout'],capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,gold[row['case']])

    def test_ordered_pipeline_reference(self):
        here=ROOT/'analysis/reimplementation/twain-edit-pipeline';rows=json.loads((here/'capture-cases.json').read_bytes());wire=(here/'original-capture-vectors.bin').read_bytes();self.assertEqual(tuple(r['case'] for r in rows),PIPELINE_CASES+PIPELINE_UI_IMAGES)
        with tempfile.TemporaryDirectory(prefix='m1136-ordered-capture-') as temporary:
            native=ROOT/'driver_reimplementation/native';binary=Path(temporary)/'test';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffp-contract=off','-DSW_TEST_API','-I'+str(native),*[str(native/(s+'.c')) for s in STEMS],str(ROOT/'test_capture_win32.c'),'-o',str(binary)],capture_output=True,timeout=60);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
            _,fitted=fitted_ui_references()
            for row in rows:
                with self.subTest(case=row['case']):
                    expected=wire[row['offset']:row['offset']+row['bytes']];self.assertEqual(hashlib.sha256(expected).hexdigest(),row['sha256']);expected=fitted[row['case']][24:] if row['mode']=='--dump-ui' else expected;r=subprocess.run([str(binary),row['case'],row['mode']],capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,expected)

    def test_saturation_reference(self):
        here=ROOT/'analysis/reimplementation/twain-saturation';rows=json.loads((here/'pipeline-cases.json').read_bytes());wire=(here/'original-pipeline-vectors.bin').read_bytes();self.assertEqual(tuple(r['case'] for r in rows),SATURATION_CASES+SATURATION_UI_IMAGES)
        with tempfile.TemporaryDirectory(prefix='m1136-saturation-pipeline-') as temporary:
            native=ROOT/'driver_reimplementation/native';binary=Path(temporary)/'test';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffp-contract=off','-DSW_TEST_API','-I'+str(native),*[str(native/(s+'.c')) for s in STEMS],str(ROOT/'test_capture_win32.c'),'-o',str(binary)],capture_output=True,timeout=60);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
            _,fitted=fitted_ui_references()
            for row in rows:
                with self.subTest(case=row['case']):
                    expected=wire[row['offset']:row['offset']+row['bytes']];self.assertEqual(hashlib.sha256(expected).hexdigest(),row['sha256']);expected=fitted[row['case']][24:] if row['mode']=='--dump-ui' else expected;r=subprocess.run([str(binary),row['case'],row['mode']],capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,expected)

    def test_gray_palette_reference(self):
        here=ROOT/'analysis/reimplementation/twain-edit-order';rows=json.loads((here/'gray-palette-cases.json').read_bytes());wire=(here/'original-gray-palette-vectors.bin').read_bytes();self.assertEqual(tuple(r['case'] for r in rows),GRAY_PALETTE_CASES)
        with tempfile.TemporaryDirectory(prefix='m1136-gray-palettes-') as temporary:
            native=ROOT/'driver_reimplementation/native';binary=Path(temporary)/'test';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffp-contract=off','-DSW_TEST_API','-I'+str(native),*[str(native/(s+'.c')) for s in STEMS],str(ROOT/'test_capture_win32.c'),'-o',str(binary)],capture_output=True,timeout=60);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
            for row in rows:
                with self.subTest(case=row['case']):
                    expected=wire[row['offset']:row['offset']+row['bytes']];self.assertEqual(hashlib.sha256(expected).hexdigest(),row['sha256']);r=subprocess.run([str(binary),row['case'],'--dump-orientation'],capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,expected)

    def check(self, flags):
        with tempfile.TemporaryDirectory(prefix='m1136-bound-capture-') as temporary:
            native = ROOT/'driver_reimplementation/native'
            binary = Path(temporary)/'test'
            args = [shutil.which('cc'), '-std=c11', '-Wall', '-Wextra', '-Werror',
                    '-ffp-contract=off', '-DSW_TEST_API', '-I'+str(native), *flags,
                    *[str(native/(stem+'.c')) for stem in STEMS], str(ROOT/'test_capture_win32.c'), '-o', str(binary)]
            result = subprocess.run(args, capture_output=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stderr.decode(errors='replace'))
            for case in CASES:
                with self.subTest(case=case):
                    result = subprocess.run([str(binary), case], capture_output=True, timeout=30)
                    self.assertEqual(result.returncode, 0, result.stderr.decode(errors='replace'))
                    self.assertEqual(result.stdout, (case+' bound capture passed; synthetic API only\n').encode())
                    self.assertFalse(result.stderr)

    def test_optimized(self):
        self.check(['-O2'])

    def test_asan_ubsan(self):
        self.check(['-O1', '-fsanitize=address,undefined', '-fno-omit-frame-pointer'])

    def test_orientation_transfer_decoding(self):
        from PIL import Image
        with tempfile.TemporaryDirectory(prefix='m1136-orientation-transfers-') as temporary:
            native=ROOT/'driver_reimplementation/native';binary=Path(temporary)/'test';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffp-contract=off','-DSW_TEST_API','-I'+str(native),*[str(native/(s+'.c')) for s in STEMS],str(ROOT/'test_capture_win32.c'),'-o',str(binary)],capture_output=True,timeout=60);self.assertEqual(r.returncode,0,r.stderr.decode());baseline={};images=0
            for case in ORIENTATION_CASES:
                r=subprocess.run([str(binary),case,'--dump-orientation'],capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr);self.assertGreater(len(r.stdout),800);magic,w,h,pixel,flag,xfer,stride,n=struct.unpack_from('<8I',r.stdout);self.assertEqual(magic,0x3144524f);palette=r.stdout[32:800];raw=r.stdout[800:];self.assertEqual(len(raw),n)
                if xfer==0:
                    count=struct.unpack_from('<I',raw,32)[0];offset=40+4*count;bmp=b'BM'+struct.pack('<IHHI',14+n,0,0,14+offset)+raw;image=Image.open(io.BytesIO(bmp)).convert('RGB')
                elif xfer==1:image=Image.open(io.BytesIO(raw)).convert('RGB')
                else:
                    image=Image.frombytes('1' if pixel==0 else 'RGB' if pixel==2 else 'P' if pixel==3 else 'L',(w,h),raw,'raw','1' if pixel==0 else 'RGB' if pixel==2 else 'P' if pixel==3 else 'L',stride,1)
                    if pixel==3:image.putpalette(palette)
                    image=image.convert('RGB')
                self.assertEqual(image.size,(w,h));high=int(case.rsplit('-',1)[1]);key=(pixel,xfer,high)
                if flag==0:baseline[key]=image.copy()
                else:
                    expected=baseline[key].copy()
                    if flag&4:expected=expected.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
                    for _ in range(flag&3):expected=expected.transpose(Image.Transpose.ROTATE_270)
                    self.assertEqual(image.size,expected.size);self.assertEqual(image.tobytes(),expected.tobytes(),case)
                encoded=io.BytesIO();image.save(encoded,format='PNG');self.assertEqual(Image.open(io.BytesIO(encoded.getvalue())).convert('RGB').tobytes(),image.tobytes());images+=1
            self.assertEqual(images,192)

    def test_ui_preview_decoding(self):
        from PIL import Image
        with tempfile.TemporaryDirectory(prefix='m1136-settings-images-') as temporary:
            native=ROOT/'driver_reimplementation/native';binary=Path(temporary)/'test'
            result=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffp-contract=off','-DSW_TEST_API','-I'+str(native),*[str(native/(s+'.c')) for s in STEMS],str(ROOT/'test_capture_win32.c'),'-o',str(binary)],capture_output=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stderr.decode())
            for pixel in ('rgb','gray','bw','indexed'):
                result=subprocess.run([str(binary),'ui-preview-'+pixel,'--dump-ui'],capture_output=True,timeout=30);self.assertEqual(result.returncode,0,result.stderr.decode());self.assertFalse(result.stderr);raw=result.stdout
                size,w,h,planes,bits=struct.unpack_from('<IiiHH',raw);self.assertEqual((size,w,h,planes),(40,32,21,1));self.assertEqual(bits,{'rgb':24,'gray':8,'bw':8,'indexed':24}[pixel]);count=struct.unpack_from('<I',raw,32)[0];offset=40+4*count;stride=((w*bits+31)//32)*4;expected=bytearray()
                for y in range(h):
                    row=raw[offset+(h-1-y)*stride:offset+(h-y)*stride]
                    for x in range(w):
                        if bits==24:expected.extend(row[3*x:3*x+3][::-1])
                        else:
                            index=((row[x//8]>>(7-x%8))&1) if bits==1 else row[x];self.assertLess(index,count);expected.extend(raw[40+4*index:43+4*index][::-1])
                bmp=b'BM'+struct.pack('<IHHI',len(raw)+14,0,0,offset+14)+raw;image=Image.open(io.BytesIO(bmp)).convert('RGB');self.assertEqual(image.size,(w,h));self.assertEqual(image.tobytes(),bytes(expected));encoded=io.BytesIO();image.save(encoded,format='PNG');self.assertEqual(Image.open(io.BytesIO(encoded.getvalue())).convert('RGB').tobytes(),bytes(expected))


if __name__ == '__main__':
    unittest.main()
