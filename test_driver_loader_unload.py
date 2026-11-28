"""Synthetic lifecycle contracts; no Windows DLL load, FreeLibrary or execution."""
import unittest
from driver_reimplementation.loader_unload import LibraryLifecycle,unload_manifest
from driver_reimplementation.loader import load_manifest
from driver_reimplementation.simulation import InMemoryBackend,SimulatedHandle


class Backend(InMemoryBackend):
    def __init__(self,names):super().__init__(names);self.free_result=True;self.on_free=None
    def free_library(self,handle):
        self.events.append(('free',handle))
        if self.on_free:self.on_free(handle)
        return self.free_result


class Lifecycle(unittest.TestCase):
    def make(self,available=None):
        backend=Backend([row.name for row in load_manifest().libraries] if available is None else available)
        return LibraryLifecycle(backend),backend
    def frees(self,backend):return [e[1].name for e in backend.events if e[0]=='free']

    def test_all38_unload_once_in_original_order_and_preserve_eight_omissions(self):
        model,backend=self.make();model.load_libraries(0xffffffff,0xff)
        before=dict(model.state.symbols);self.assertIsNone(model.unload_libraries(0xffffffff,0xff))
        self.assertEqual(self.frees(backend),[s.name for s in model.manifest.libraries])
        self.assertEqual(model.get_loaded_libraries(),0)
        for row in model.unload_specs:
            for name in row.clear_slots:self.assertIsNone(model.state.symbols[name])
            for name in row.retained_slots:self.assertIs(model.state.symbols[name],before[name])
        self.assertEqual(sum(v is not None for v in model.state.symbols.values()),8)
        self.assertEqual(set(model.state.request_counts.values()),{0})

    def test_each_primary_and_secondary_selector_matches_loaded_group(self):
        for bit in range(32):
            for secondary in (0,1,2,4,8,16,32,64,128,255,256):
                model,backend=self.make();model.load_libraries(1<<bit,secondary)
                expected=[row.name for row in model.manifest.libraries if model.state.handles[row.handle_slot] is not None]
                model.unload_libraries(1<<bit,secondary)
                self.assertEqual(self.frees(backend),expected)
                self.assertEqual(model.get_loaded_libraries(),0)

    def test_two_requests_delay_free_until_second_unload(self):
        model,backend=self.make();model.load_libraries(1,0);model.load_libraries(1,0)
        original=model.state.handles['m_hLTKrnDll'];symbols=dict(model.state.symbols)
        model.unload_libraries(1,0);self.assertFalse(self.frees(backend))
        self.assertIs(model.state.handles['m_hLTKrnDll'],original);self.assertEqual(model.state.symbols,symbols)
        model.unload_libraries(1,0);self.assertEqual(self.frees(backend),['LTKRN15U.DLL'])

    def test_failed_load_request_is_decremented_without_free(self):
        model,backend=self.make([]);model.load_libraries(1,0)
        self.assertEqual(model.state.request_counts['m_hLTKrnDll'],1)
        model.unload_libraries(1,0);self.assertEqual(model.state.request_counts['m_hLTKrnDll'],0)
        self.assertFalse(self.frees(backend))

    def test_zero_counter_wraps_even_without_handle(self):
        model,backend=self.make();model.unload_libraries(1,0)
        self.assertEqual(model.state.request_counts['m_hLTKrnDll'],0xffffffff)
        self.assertFalse(self.frees(backend))

    def test_wrap_with_live_handle_does_not_silently_repair_counter(self):
        model,backend=self.make();model.load_libraries(1,0);model.state.request_counts['m_hLTKrnDll']=0
        original=model.state.handles['m_hLTKrnDll'];model.unload_libraries(1,0)
        self.assertIs(model.state.handles['m_hLTKrnDll'],original);self.assertFalse(self.frees(backend))
        self.assertEqual(model.state.request_counts['m_hLTKrnDll'],0xffffffff)

    def test_symbols_clear_before_free_and_handle_clears_after_even_false_return(self):
        model,backend=self.make();model.load_libraries(1,0);backend.free_result=False
        def inspect(handle):
            self.assertIs(model.state.handles['m_hLTKrnDll'],handle)
            self.assertTrue(all(model.state.symbols[s] is None for s in model.unload_specs[0].clear_slots))
            self.assertEqual(model.state.request_counts['m_hLTKrnDll'],0)
        backend.on_free=inspect;model.unload_libraries(1,0)
        self.assertIsNone(model.state.handles['m_hLTKrnDll'])

    def test_backend_exception_preserves_prefix_and_does_not_invent_return(self):
        model,backend=self.make();model.load_libraries(1,0);original=model.state.handles['m_hLTKrnDll']
        def fail(handle):raise RuntimeError('injected callback failure')
        backend.on_free=fail
        with self.assertRaises(RuntimeError):model.unload_libraries(1,0)
        self.assertIs(model.state.handles['m_hLTKrnDll'],original)
        self.assertEqual(model.state.request_counts['m_hLTKrnDll'],0)
        self.assertTrue(all(model.state.symbols[s] is None for s in model.unload_specs[0].clear_slots))

    def test_unselected_loaded_library_and_report_only_handle_remain(self):
        model,backend=self.make();model.load_libraries(3,0)
        orphan=SimulatedHandle('REPORT-ONLY');model.state.handles['m_hLDKrnDll']=orphan
        model.unload_libraries(1,0)
        self.assertEqual(self.frees(backend),['LTKRN15U.DLL']);self.assertEqual(model.get_loaded_libraries(),2|0x20000)
        self.assertIs(model.state.handles['m_hLDKrnDll'],orphan)

    def test_reload_after_complete_unload_rebinds_symbols(self):
        model,backend=self.make();model.load_libraries(1,0);model.unload_libraries(1,0);model.load_libraries(1,0)
        self.assertEqual(model.state.request_counts['m_hLTKrnDll'],1)
        self.assertIsNotNone(model.state.symbols['pL_AccessBitmap']);self.assertEqual(model.get_loaded_libraries(),1)
        self.assertEqual(len([e for e in backend.events if e[0]=='load']),2)

    def test_invalid_masks_have_no_partial_state_change(self):
        for args in ((-1,0),(1,1<<32),(True,0),(1,'1')):
            model,backend=self.make();model.load_libraries(1,0);before=(dict(model.state.handles),dict(model.state.request_counts),dict(model.state.symbols))
            with self.assertRaises(ValueError):model.unload_libraries(*args)
            self.assertEqual((model.state.handles,model.state.request_counts,model.state.symbols),before)
            self.assertFalse(self.frees(backend))

    def test_backend_requires_explicit_free_operation(self):
        with self.assertRaises(TypeError):LibraryLifecycle(InMemoryBackend())


if __name__=='__main__':unittest.main()
