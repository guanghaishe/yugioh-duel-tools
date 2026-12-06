"""验证官方编码的往返、损坏拒绝和 Windows 资源构建完整性。"""

import os
import struct
import tempfile
import unittest
import zlib
from pathlib import Path

from duel_score_trainer.archive import (
    ArchiveError,
    Member,
    decode_trainer,
    encode_trainer,
    member_hashes,
    pack_archive,
    replace_table,
    unpack_archive,
)
from duel_score_trainer.build import WORKSPACE, build_trainer, trainer_resource

XML = '<?xml version="1.0" encoding="utf-8"?><CheatTable><LuaScript>-- 中文验证</LuaScript></CheatTable>'.encode()
SOURCE = Path(r'D:/4_relaxation/410_游戏/Yugioh DuelLinks/9000-dlpc260924.exe')


class ArchiveTests(unittest.TestCase):
    def test_protected_roundtrip_and_plain_xml(self):
        protected = encode_trainer(XML)
        self.assertNotEqual(protected[:5], b'CHEAT')
        self.assertEqual(decode_trainer(protected), XML)
        self.assertEqual(decode_trainer(XML), XML)

    def test_bad_xml_corrupt_protection_and_truncation(self):
        for data in (b'<root/>', b'<!DOCTYPE a><CheatTable/>', b'bad', encode_trainer(XML)[:-1]):
            with self.subTest(data=data[:15]), self.assertRaises(ArchiveError):
                decode_trainer(data)

    def test_archive_roundtrip_and_only_table_replaced(self):
        members = [Member('CET_TRAINER.CETRAINER', '', encode_trainer(XML)),
                   Member('engine.exe', '', b'MZ\0\xff'), Member('库.dll', 'plugins', b'library')]
        self.assertEqual(unpack_archive(pack_archive(members)), members)
        new_xml = b'<?xml version="1.0"?><CheatTable/>'
        replaced = replace_table(members, new_xml)
        rebuilt = unpack_archive(pack_archive(replaced))
        self.assertEqual(rebuilt[1:], members[1:])
        self.assertEqual(decode_trainer(rebuilt[0].data), new_xml)
        self.assertEqual(member_hashes(members)['engine.exe']['sha256'],
                         member_hashes(rebuilt)['engine.exe']['sha256'])

    def test_count_duplicate_traversal_and_truncated_stream(self):
        cases = [[Member('x', '', b'a'), Member('X', '', b'b')],
                 [Member('x', '..', b'a')], [Member('x', 'C:\\outside', b'a')]]
        for members in cases:
            with self.subTest(members=members), self.assertRaises(ArchiveError):
                pack_archive(members)
        valid = pack_archive([Member('x', '', b'a')])
        for data in (valid[:-1], valid + b'extra', struct.pack('<I', 1025) + valid[4:]):
            with self.assertRaises(ArchiveError):
                unpack_archive(data)

    def test_inflated_length_and_missing_table(self):
        compressor = zlib.compressobj(wbits=-15)
        invalid = compressor.compress(struct.pack('<I', 100) + b'a') + compressor.flush()
        with self.assertRaises(ArchiveError):
            unpack_archive(struct.pack('<I', 1) + invalid)
        with self.assertRaises(ArchiveError):
            replace_table([Member('engine.exe', '', b'MZ')], XML)

    def test_unknown_source_hash_rejected_without_output(self):
        with tempfile.TemporaryDirectory(dir=WORKSPACE) as directory:
            directory = Path(directory)
            source, table, output = directory/'source.exe', directory/'table.CT', directory/'out.exe'
            source.write_bytes(b'MZ unknown')
            table.write_bytes(XML)
            with self.assertRaisesRegex(ArchiveError, '哈希'):
                build_trainer(source, table, output)
            self.assertFalse(output.exists())

    @unittest.skipUnless(os.name == 'nt' and SOURCE.exists(), '仅在存在已登记原文件的 Windows 主机执行')
    def test_real_archive_decode_and_resource_roundtrip(self):
        original = SOURCE.read_bytes()
        _, _, source_members = trainer_resource(original)
        self.assertEqual(len(source_members), 7)
        self.assertEqual(unpack_archive(pack_archive(source_members)), source_members)
        old_xml = decode_trainer(source_members[0].data)
        self.assertIn(b'CheatTable', old_xml)
        with tempfile.TemporaryDirectory(dir=WORKSPACE) as directory:
            directory = Path(directory)
            table, output = directory/'中文表格.CT', directory/'中文修改器.exe'
            table.write_bytes(XML)
            report = build_trainer(SOURCE, table, output)
            _, _, members = trainer_resource(output.read_bytes())
            self.assertEqual(decode_trainer(members[0].data), XML)
            self.assertEqual(members[1:], source_members[1:])
            self.assertEqual(SOURCE.read_bytes(), original)
            self.assertTrue(output.with_suffix('.exe.manifest.json').exists())
            self.assertNotEqual(report['source_sha256'], report['output_sha256'])
            with self.assertRaisesRegex(ArchiveError, '已存在'):
                build_trainer(SOURCE, table, output)


if __name__ == '__main__':
    unittest.main()
