import unittest

from util.TimeFormat import format_elapsed


class TimeFormatTest(unittest.TestCase):
    def test_elapsed_display(self):
        for seconds, expected in [
            (0, "0.00 秒"),
            (59.99, "59.99 秒"),
            (60, "60.00 秒"),
            (60.01, "1 分 0 秒"),
            (119.99, "2 分 0 秒"),
            (1582.17, "26 分 22 秒"),
        ]:
            with self.subTest(seconds=seconds):
                self.assertEqual(format_elapsed(seconds), expected)
        self.assertEqual(format_elapsed(2.31, precision=1), "2.3 秒")
