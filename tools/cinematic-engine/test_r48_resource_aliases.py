import unittest
from vulkan_resource_plan import check_limits

class ResourceAliasTests(unittest.TestCase):
    def test_equal_aliases(self):
        self.assertTrue(check_limits({'max-buffer-size': 4}, {'max_buffer_size': 8, 'max-buffer-size': 8}))

    def test_conflicting_aliases_both_orders(self):
        for entries in [(('max_buffer_size', 1), ('max-buffer-size', 8)), (('max-buffer-size', 8), ('max_buffer_size', 1))]:
            with self.subTest(entries=entries), self.assertRaises(RuntimeError):
                check_limits({'max-buffer-size': 4}, dict(entries))

    def test_malformed_alias_cannot_be_hidden(self):
        for value in (True, -1, 8.0, None):
            with self.subTest(value=value), self.assertRaises(RuntimeError):
                check_limits({'max-buffer-size': 4}, {'max_buffer_size': value, 'max-buffer-size': 8})

    def test_unknown_limits_ignored(self):
        self.assertTrue(check_limits({'max-buffer-size': 4}, {'max_buffer_size': 8, 'other': None}))

if __name__ == '__main__':
    unittest.main()
