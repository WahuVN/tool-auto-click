import unittest

import auto_combo


class HelperTests(unittest.TestCase):
    def test_virtual_key_resolution(self):
        self.assertEqual(auto_combo.resolve_virtual_key_code('a'), ord('A'))
        self.assertEqual(auto_combo.resolve_virtual_key_code('9'), ord('9'))
        self.assertEqual(auto_combo.resolve_virtual_key_code('f12'), 0x7B)
        self.assertEqual(auto_combo.resolve_virtual_key_code('right'), 0x27)
        self.assertIsNone(auto_combo.resolve_virtual_key_code('f25'))
        self.assertIsNone(auto_combo.resolve_virtual_key_code(''))

    def test_normalize_windows_path(self):
        value = auto_combo.normalize_windows_path(' C:/Games/Test/../Test/App.exe ')
        self.assertTrue(value.endswith(r'games\test\app.exe'))

    def test_deep_copy_steps_normalizes_values(self):
        source = [{'type': 'KEY', 'value': 1, 'hold': '0.04', 'gap': '0.05'}]
        copied = auto_combo.deep_copy_steps(source)
        self.assertEqual(copied, [{'type': 'key', 'value': '1', 'hold': 0.04, 'gap': 0.05}])
        copied[0]['value'] = '2'
        self.assertEqual(source[0]['value'], 1)


if __name__ == '__main__':
    unittest.main()
