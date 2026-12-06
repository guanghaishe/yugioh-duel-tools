"""检查中文脚本生成器的编码与版本输入边界。"""
import unittest

from duel_score_trainer.make_table import lua_value


class GenerationTests(unittest.TestCase):
    def test_lua_strings_keep_chinese_and_escape_controls(self):
        self.assertEqual(lua_value('中文\n"\\'), '\"中文\\010\\"\\\\\"')
    def test_boolean_does_not_become_integer(self):
        self.assertEqual(lua_value([True, False, None, 12]), '{true,false,nil,12}')
    def test_unsupported_type_rejected(self):
        with self.assertRaises(TypeError): lua_value(1.25)
