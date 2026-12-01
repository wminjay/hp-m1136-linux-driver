import unittest

from device_protocol import parse_media_details_xml, parse_media_handling_xml


PREFIX = (b'<m:MediaHandlingDyn xmlns:m="http://www.hp.com/schemas/imaging/con/ledm/mediahandlingdyn/2007/11/21" '
          b'xmlns:d="http://www.hp.com/schemas/imaging/con/dictionaries/1.0/" xmlns:o="urn:other">')
SUFFIX = b'</m:MediaHandlingDyn>'


class MediaDetailsFields(unittest.TestCase):
    def test_reported_m1136_defaults_and_media(self):
        body = (PREFIX + b'<m:MediaHandlingInfo><d:NumOfInputTrays>1</d:NumOfInputTrays>'
                b'<d:NumOfOutputBins>1</d:NumOfOutputBins><d:DefaultInputTray>Tray1</d:DefaultInputTray>'
                b'<d:DefaultOutputBin>OutputBin1</d:DefaultOutputBin></m:MediaHandlingInfo>'
                b'<m:InputTray><d:InputBin>Tray1</d:InputBin><d:MediaType>plain</d:MediaType>'
                b'<d:MediaSizeName>iso_a4_210x297mm</d:MediaSizeName></m:InputTray>'
                b'<m:OutputBin><d:HPOutputBin>OutputBin1</d:HPOutputBin>'
                b'<d:MediaHandlingDeviceFunctionType>print</d:MediaHandlingDeviceFunctionType></m:OutputBin>' + SUFFIX)
        self.assertEqual(parse_media_details_xml(body), dict(default_input_tray='Tray1', default_output_bin='OutputBin1',
                         input_tray_media=[dict(input_bin='Tray1', media_type='plain',
                                                media_size_name='iso_a4_210x297mm')]))
        self.assertEqual(parse_media_handling_xml(body), dict(input_trays=['Tray1'], accessories=[]))

    def test_missing_empty_and_unknown_values_preserve_tray_order(self):
        body = (PREFIX + b'<m:MediaHandlingInfo><d:DefaultOutputBin> </d:DefaultOutputBin></m:MediaHandlingInfo>'
                b'<m:InputTray><d:InputBin>ZFuture</d:InputBin><d:MediaType>unmapped-type</d:MediaType></m:InputTray>'
                b'<m:InputTray><d:InputBin>AFirst</d:InputBin><d:MediaSizeName>0</d:MediaSizeName></m:InputTray>'
                b'<m:InputTray/>' + SUFFIX)
        self.assertEqual(parse_media_details_xml(body), dict(default_input_tray=None, default_output_bin=None,
                         input_tray_media=[dict(input_bin='ZFuture', media_type='unmapped-type', media_size_name=None),
                                           dict(input_bin='AFirst', media_type=None, media_size_name='0'),
                                           dict(input_bin=None, media_type=None, media_size_name=None)]))

    def test_only_direct_expected_namespace_groups_and_values_count(self):
        body = (PREFIX + b'<o:MediaHandlingInfo><d:DefaultInputTray>foreign</d:DefaultInputTray></o:MediaHandlingInfo>'
                b'<o:outer><m:MediaHandlingInfo><d:DefaultInputTray>nested</d:DefaultInputTray>'
                b'</m:MediaHandlingInfo></o:outer><m:InputTray><o:MediaType>foreign</o:MediaType>'
                b'<o:outer><d:MediaSizeName>nested</d:MediaSizeName></o:outer></m:InputTray>'
                b'<o:InputTray><d:InputBin>foreign</d:InputBin></o:InputTray>' + SUFFIX)
        self.assertEqual(parse_media_details_xml(body), dict(default_input_tray=None, default_output_bin=None,
                         input_tray_media=[dict(input_bin=None, media_type=None, media_size_name=None)]))
        with self.assertRaisesRegex(ValueError, 'Not a MediaHandlingDyn 2007/11/21 document'):
            parse_media_details_xml(b'<MediaHandlingDyn/>')
        self.assertEqual(parse_media_handling_xml(b'<MediaHandlingDyn/>'), dict(input_trays=[], accessories=[]))

    def test_rejects_duplicate_groups_fields_and_nested_scalar_content(self):
        for body, error in (
            (b'<m:MediaHandlingInfo/><m:MediaHandlingInfo/>', 'Duplicate MediaHandlingInfo'),
            (b'<m:MediaHandlingInfo><d:DefaultOutputBin/><d:DefaultOutputBin/></m:MediaHandlingInfo>',
             'Invalid media details DefaultOutputBin'),
            (b'<m:InputTray><d:MediaType>a</d:MediaType><d:MediaType>b</d:MediaType></m:InputTray>',
             'Invalid media details MediaType'),
            (b'<m:InputTray><d:MediaSizeName>A4<o:bad/></d:MediaSizeName></m:InputTray>',
             'Invalid media details MediaSizeName'),
        ):
            with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                parse_media_details_xml(PREFIX + body + SUFFIX)

    def test_bounds_fields_tray_count_and_ascii_summary(self):
        long_value = b'<m:InputTray><d:InputBin>' + b'a' * 129 + b'</d:InputBin></m:InputTray>'
        non_ascii = '<m:InputTray><d:MediaSizeName>' + '\u2603' * 128 + '</d:MediaSizeName></m:InputTray>'
        for body, error in ((long_value, 'Invalid media details InputBin'),
                            (b'<m:InputTray/>' * 65, 'Too many InputTray'),
                            (non_ascii.encode('utf-8') * 64, 'summary exceeds the receipt budget')):
            with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                parse_media_details_xml(PREFIX + body + SUFFIX)
