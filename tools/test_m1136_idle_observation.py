import unittest

from tools.m1136_idle_observation import FIVE_HOURS_MS, compare


class IdleObservationTests(unittest.TestCase):
    def setUp(self):
        self.before = dict(boot_id='boot', port_inode=12, usb_address=7, urb_count=1196,
                           boot_ms=200_000, connected_ms=100_000)
        self.after = dict(self.before, boot_ms=200_000 + FIVE_HOURS_MS,
                          connected_ms=100_000 + FIVE_HOURS_MS)

    def test_same_printer_without_usb_activity_for_five_hours(self):
        self.assertEqual(compare(self.before, self.after)['observed_idle_ms'], FIVE_HOURS_MS)

    def test_rejects_short_window_even_if_one_clock_reaches_boundary(self):
        after = dict(self.after, connected_ms=self.after['connected_ms'] - 1)
        with self.assertRaisesRegex(ValueError, 'shorter than five hours'):
            compare(self.before, after)

    def test_rejects_changed_or_replaced_device(self):
        for key, value in [('boot_id', 'other'), ('port_inode', 13), ('usb_address', 8)]:
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'enumeration changed'):
                compare(self.before, dict(self.after, **{key: value}))

    def test_rejects_traffic_and_connection_timer_reset(self):
        with self.assertRaisesRegex(ValueError, 'counter changed'):
            compare(self.before, dict(self.after, urb_count=1197))
        with self.assertRaisesRegex(ValueError, 'connection duration'):
            compare(self.before, dict(self.after, connected_ms=5))

    def test_live_sample_must_remain_idle_after_the_saved_timer(self):
        live = dict(self.after, boot_ms=self.after['boot_ms'] + 3000,
                    connected_ms=self.after['connected_ms'] + 3000)
        self.assertEqual(compare(self.before, self.after, live=live)['unchanged_since_after_ms'], 3000)
        for changes, error in (
            (dict(urb_count=1197), 'counter changed'),
            (dict(port_inode=13), 'enumeration changed'),
            (dict(boot_ms=self.after['boot_ms'] - 1), 'connection duration'),
        ):
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, error):
                compare(self.before, self.after, live=dict(live, **changes))
