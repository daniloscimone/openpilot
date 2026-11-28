import unittest

from total import add_tax


class TotalTests(unittest.TestCase):
    def test_add_tax(self):
        self.assertEqual(add_tax(100.0, 0.22), 122.0)
