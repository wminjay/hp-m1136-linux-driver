"""Synthetic tests; no DLLs or printer are opened by this suite."""
import unittest
from driver_reimplementation.loader import LibraryLoader, load_manifest
from driver_reimplementation.simulation import InMemoryBackend, SimulatedHandle, SimulatedSymbol

# Independent test expectation for the reviewed selector table, not obtained
# from the implementation's manifest at test time. Values are interface facts.
PRIMARY = {
    1:['LTKRN'], 2:['LTDIS'], 4:['LTFIL'],
    8:['LTIMGCOR','LTIMGCLR','LTIMGSFX','LTIMGEFX'], 0x10:['LTEFX'],
    0x4000000:['LTDLGCLR','LTDLGEFX','LTDLGFILE','LTDLGIMG','LTDLGIMGDOC','LTDLGIMGEFX','LTDLGKRN','LTDLGWEB'],
    0x40:['LTTWN'],0x80:['LTSCR'],0x100:['LTANN'],0x400:['LTNET'],
    0x1000000:['LTWEB'],0x1000:['LTTMB'],0x2000:['LTLST'],0x4000:['LVKRN'],
    0x8000:['LVDLG'],0x10000:['LTBAR'],0x40000:['LTAUT'],0x80000:['LTCON'],
    0x400000:['LTTLB'],0x100000:['LTPNT'],0x800000:['LTPDG'],0x2000000:['LTSGM'],
    0x8000000:['LTZMV'],0x10000000:['LTIMGOPT'],0x20000000:['LCMRC'],
    0x40000000:['LTIVW'],0x80000000:['LTCLR'],0x200000:['LTNTF'],
}


def dll(stem):
    return stem+'15U.DLL'


class LoaderTests(unittest.TestCase):
    def make(self, available=None, missing=()):
        names = [dll(n) for group in PRIMARY.values() for n in group] if available is None else available
        backend = InMemoryBackend(names, missing)
        return LibraryLoader(backend), backend

    def test_manifest_counts_and_unique_slots(self):
        m = load_manifest()
        self.assertEqual(len(m.libraries),38)
        slots = [b.slot for s in m.libraries for b in s.bindings]
        self.assertEqual(len(slots),1603)
        self.assertEqual(len(set(slots)),1603)

    def test_initial_empty(self):
        model, backend = self.make()
        self.assertEqual(model.get_loaded_libraries(),0)
        self.assertEqual(model.load_libraries(0,0),0)
        self.assertFalse(backend.events)

    def test_every_primary_bit(self):
        for bit in range(32):
            mask = 1 << bit
            with self.subTest(mask=hex(mask)):
                model, backend = self.make()
                model.load_libraries(mask,0xff)
                self.assertEqual([e[1] for e in backend.events if e[0]=='load'],
                                 [dll(n) for n in PRIMARY.get(mask,[])])

    def test_groups_require_secondary_selection(self):
        model, backend = self.make()
        model.load_libraries(8 | 0x4000000,0)
        self.assertFalse(backend.events)
        self.assertTrue(all(n==0 for n in model.state.request_counts.values()))

    def test_each_image_secondary_bit(self):
        for bit, name in enumerate(PRIMARY[8]):
            with self.subTest(name=name):
                model, backend = self.make()
                model.load_libraries(8,1 << bit)
                self.assertEqual([e[1] for e in backend.events if e[0]=='load'],[dll(name)])

    def test_each_dialog_secondary_bit(self):
        expected = ['LTDLGIMGEFX','LTDLGEFX','LTDLGFILE','LTDLGIMG',
                    'LTDLGIMGDOC','LTDLGCLR','LTDLGKRN','LTDLGWEB']
        for bit, name in enumerate(expected):
            with self.subTest(name=name):
                model, backend = self.make()
                model.load_libraries(0x4000000,1 << bit)
                self.assertEqual([e[1] for e in backend.events if e[0]=='load'],[dll(name)])

    def test_shared_secondary_mask_applies_to_both_groups(self):
        model, backend = self.make()
        self.assertEqual(model.load_libraries(8 | 0x4000000,2),8 | 0x4000000)
        self.assertEqual([e[1] for e in backend.events if e[0]=='load'],[dll('LTIMGCLR'),dll('LTDLGEFX')])

    def test_unknown_secondary_bits_are_ignored(self):
        model, backend = self.make()
        model.load_libraries(8 | 0x4000000,0xffffff00)
        self.assertFalse(backend.events)

    def test_all_loads_and_bindings_in_original_order(self):
        model, backend = self.make()
        mask = model.load_libraries(0xffffffff,0xff)
        self.assertEqual(mask,0xffddf5df)
        self.assertEqual([e[1] for e in backend.events if e[0]=='load'],
                         [dll(n) for group in PRIMARY.values() for n in group])
        resolves = [e for e in backend.events if e[0]=='resolve']
        self.assertEqual(len(resolves),1603)
        by_handle = {s.handle_slot:s.name for s in model.manifest.libraries}
        expected = [(by_handle[b.source_handle],b.export)
                    for s in model.manifest.libraries for b in s.bindings]
        self.assertEqual([e[1:] for e in resolves],expected)
        for spec in model.manifest.libraries:
            for binding in spec.bindings:
                with self.subTest(slot=binding.slot):
                    self.assertEqual(model.state.symbols[binding.slot],
                                     SimulatedSymbol(by_handle[binding.source_handle],binding.export))

    def test_ordinal_lookup_is_not_a_string(self):
        model, backend = self.make()
        model.load_libraries(0x4000,0)
        self.assertIn(('resolve',dll('LVKRN'),1220),backend.events)
        self.assertEqual(model.state.symbols['pL_VecDuplicateObjectDescriptor'],SimulatedSymbol(dll('LVKRN'),1220))

    def test_failed_load_still_increments_and_can_be_retried(self):
        model, backend = self.make([])
        self.assertEqual(model.load_libraries(1,0),0)
        self.assertEqual(model.state.request_counts['m_hLTKrnDll'],1)
        backend.available.add(dll('LTKRN'))
        self.assertEqual(model.load_libraries(1,0),1)
        self.assertEqual(model.state.request_counts['m_hLTKrnDll'],2)
        self.assertEqual(sum(e[0]=='load' for e in backend.events),2)

    def test_existing_handle_increments_without_reloading(self):
        model, backend = self.make()
        model.load_libraries(1,0)
        events = list(backend.events)
        self.assertEqual(model.load_libraries(1,0),1)
        self.assertEqual(backend.events,events)
        self.assertEqual(model.state.request_counts['m_hLTKrnDll'],2)

    def test_counter_wraps_as_unsigned_32_bit(self):
        model, _ = self.make([])
        model.state.request_counts['m_hLTKrnDll'] = 0xffffffff
        model.load_libraries(1,0)
        self.assertEqual(model.state.request_counts['m_hLTKrnDll'],0)

    def test_missing_symbol_does_not_undo_loaded_handle_or_retry(self):
        missing = (dll('LTKRN'),'L_AccessBitmap')
        model, backend = self.make(missing=[missing])
        self.assertEqual(model.load_libraries(1,0),1)
        self.assertIsNone(model.state.symbols['pL_AccessBitmap'])
        backend.missing_symbols.clear()
        model.load_libraries(1,0)
        self.assertIsNone(model.state.symbols['pL_AccessBitmap'])

    def test_missing_library_does_not_stop_later_libraries(self):
        model, backend = self.make([dll('LTDIS')])
        self.assertEqual(model.load_libraries(3,0),2)
        self.assertEqual([e[1] for e in backend.events if e[0]=='load'],[dll('LTKRN'),dll('LTDIS')])

    def test_cross_module_queries_pass_null_without_loading_dependency(self):
        model, backend = self.make()
        self.assertEqual(model.load_libraries(8,8),0)
        self.assertIn(('resolve',None,'L_CorrelationBitmap'),backend.events)
        self.assertIn(('resolve',None,'L_CorrelationListBitmap'),backend.events)
        self.assertEqual([e[1] for e in backend.events if e[0]=='load'],[dll('LTIMGEFX')])
        self.assertIsNone(model.state.symbols['pL_CorrelationBitmap'])

    def test_later_loading_core_does_not_rebind_loaded_effects(self):
        model, _ = self.make()
        model.load_libraries(8,8)
        self.assertEqual(model.load_libraries(8,9),8)
        self.assertIsNone(model.state.symbols['pL_CorrelationBitmap'])

    def test_core_then_effects_uses_core_handle_for_two_symbols(self):
        model, _ = self.make()
        model.load_libraries(8,9)
        self.assertEqual(model.state.symbols['pL_CorrelationBitmap'],SimulatedSymbol(dll('LTIMGCOR'),'L_CorrelationBitmap'))
        self.assertEqual(model.state.symbols['pL_AddBitmapNoise'],SimulatedSymbol(dll('LTIMGEFX'),'L_AddBitmapNoise'))

    def test_nitf_handle_not_reported(self):
        model, _ = self.make()
        self.assertEqual(model.load_libraries(0x200000,0),0)
        self.assertIsNotNone(model.state.handles['m_hLTNitfDll'])

    def test_report_only_legacy_handle(self):
        model, backend = self.make()
        self.assertEqual(model.load_libraries(0x20000,0),0)
        self.assertFalse(backend.events)
        model.state.handles['m_hLDKrnDll'] = SimulatedHandle('external-test-state')
        self.assertEqual(model.get_loaded_libraries(),0x20000)

    def test_vector_probe_order_identity_and_ignored_return(self):
        model, backend = self.make()
        backend.vector_returns['L_VecInit'] = -1
        self.assertEqual(model.load_libraries(0x4000,0),0x4000)
        calls = [e for e in backend.events if e[0]=='invoke']
        self.assertEqual([e[1] for e in calls],['L_VecInit','L_VecFree'])
        self.assertIs(calls[0][2],calls[1][2])
        self.assertEqual(calls[0][2].size,908)

    def test_zero_mask_still_probes_already_loaded_vector_library(self):
        model, backend = self.make()
        model.load_libraries(0x4000,0)
        count = model.state.request_counts['m_hLVKrnDll']
        before = len(backend.events)
        model.load_libraries(0,0)
        self.assertEqual([e[0] for e in backend.events[before:]],['invoke','invoke'])
        self.assertEqual(model.state.request_counts['m_hLVKrnDll'],count)
        calls = [e for e in backend.events if e[0]=='invoke']
        self.assertIsNot(calls[0][2],calls[2][2])

    def test_vector_probe_requires_both_symbols(self):
        for name in ('L_VecInit','L_VecFree'):
            with self.subTest(name=name):
                model, backend = self.make(missing=[(dll('LVKRN'),name)])
                self.assertEqual(model.load_libraries(0x4000,0),0x4000)
                self.assertFalse([e for e in backend.events if e[0]=='invoke'])

    def test_invalid_python_arguments_do_not_mutate_state(self):
        for value in (-1,0x100000000,True,'1',1.0):
            for primary, secondary in ((value,0),(0,value)):
                with self.subTest(primary=primary,secondary=secondary):
                    model, backend = self.make()
                    with self.assertRaises(ValueError):
                        model.load_libraries(primary,secondary)
                    self.assertFalse(backend.events)
                    self.assertTrue(all(n==0 for n in model.state.request_counts.values()))

    def test_model_instances_do_not_share_state(self):
        first, _ = self.make()
        second, _ = self.make()
        first.load_libraries(1,0)
        self.assertEqual(second.get_loaded_libraries(),0)
        self.assertEqual(second.state.request_counts['m_hLTKrnDll'],0)


if __name__=='__main__':
    unittest.main()
