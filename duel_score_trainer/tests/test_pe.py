"""使用合成 PE 验证边界和有符号地址计算，不依赖真实进程。"""

import struct
import tempfile
import unittest
from pathlib import Path

from duel_score_trainer.analyze import (
    analyze_dll,
    instructions,
    lp_model,
    resolve_root,
    root_references,
)
from duel_score_trainer.pe import PE, PEError


def sample_pe():
    data = bytearray(0xc00)
    data[:2] = b'MZ'
    struct.pack_into('<I', data, 0x3c, 0x80)
    data[0x80:0x84] = b'PE\0\0'
    struct.pack_into('<HH', data, 0x84, 0x8664, 2)
    struct.pack_into('<H', data, 0x94, 240)
    optional = 0x98
    struct.pack_into('<H', data, optional, 0x20b)
    struct.pack_into('<Q', data, optional + 24, 0x180000000)
    struct.pack_into('<II', data, optional + 56, 0x4000, 0x200)
    struct.pack_into('<I', data, optional + 108, 16)
    struct.pack_into('<II', data, optional + 112, 0x2000, 0x100)
    for pos, name, size, rva, raw_size, raw, flags in [
            (0x188, b'.text', 0x400, 0x1000, 0x400, 0x200, 0x60000020),
            (0x1b0, b'.data', 0x800, 0x2000, 0x600, 0x600, 0xc0000040)]:
        data[pos:pos + len(name)] = name
        struct.pack_into('<IIII', data, pos + 8, size, rva, raw_size, raw)
        struct.pack_into('<I', data, pos + 36, flags)
    # 一条命名导出，其表项与名称都位于资源之外的有效文件范围。
    struct.pack_into('<IIHHIIIIIII', data, 0x600, 0, 0, 0, 0, 0, 1, 1, 1,
                     0x2040, 0x2044, 0x2048)
    struct.pack_into('<IIH', data, 0x640, 0x1000, 0x2050, 0)
    data[0x650:0x658] = b'Example\0'
    data[0x200] = 0xc3
    return data


class PETests(unittest.TestCase):
    def test_rva_file_offset_and_virtual_tail(self):
        pe = PE(bytes(sample_pe()))
        self.assertEqual(pe.rva_to_offset(0x1020, 4), 0x220)
        self.assertEqual(pe.read_rva(0x1000, 1), b'\xc3')
        self.assertEqual(pe.rva_to_offset(0x100, 2), 0x100)
        with self.assertRaises(PEError):
            pe.rva_to_offset(0x2600, 1)
        with self.assertRaises(PEError):
            pe.rva_to_offset(0x13ff, 2)

    def test_exports_and_bad_ordinal(self):
        data = sample_pe()
        self.assertEqual(PE(bytes(data)).exports(), {'Example': 0x1000})
        struct.pack_into('<H', data, 0x648, 1)
        with self.assertRaises(PEError):
            PE(bytes(data)).exports()

    def test_export_array_outside_raw_data(self):
        data = sample_pe()
        struct.pack_into('<I', data, 0x600 + 32, 0x25ff)
        with self.assertRaises(PEError):
            PE(bytes(data)).exports()

    def test_truncated_header_and_section(self):
        for length in (1, 80, 0x100, 0x700):
            with self.subTest(length=length), self.assertRaises(PEError):
                PE(bytes(sample_pe()[:length]))

    def test_positive_and_negative_jumps(self):
        data = sample_pe()
        data[0x200:0x205] = b'\xe9' + struct.pack('<i', 0x1b)
        data[0x220:0x222] = b'\xeb\xee'
        data[0x210] = 0xc3
        self.assertEqual(PE(bytes(data)).follow_jump(0x1000), 0x1010)

    def test_jump_cycle_outside_and_depth(self):
        for code in (b'\xeb\xfe', b'\xe9' + struct.pack('<i', 0x9000)):
            data = sample_pe()
            data[0x200:0x200 + len(code)] = code
            with self.assertRaises(PEError):
                PE(bytes(data)).follow_jump(0x1000)
        data = sample_pe()
        data[0x200:0x205] = b'\xe9' + struct.pack('<i', 0x1b)
        data[0x220] = 0xc3
        with self.assertRaises(PEError):
            PE(bytes(data)).follow_jump(0x1000, max_depth=0)

    def test_signed_rip_reference_and_width(self):
        for code_rva, target in ((0x1000, 0x2200), (0x2100, 0x2000)):
            data = sample_pe()
            # 第二种布局让代码从可执行的数据节读取负位移，目标仍属于同一可写节。
            if code_rva == 0x2100:
                struct.pack_into('<I', data, 0x1b0 + 36, 0xe0000040)
            pe = PE(bytes(data))
            offset = pe.rva_to_offset(code_rva, 8)
            data[offset:offset + 8] = b'\x48\x8b\x05' + struct.pack('<i', target-code_rva-7) + b'\xc3'
            pe = PE(bytes(data))
            decoded = instructions(pe, code_rva)
            # 目标必须是非可执行数据段，因此负位移单独验证反汇编位移。
            self.assertEqual(decoded[0].address + decoded[0].size + decoded[0].operands[1].mem.disp, target)
            if code_rva == 0x1000:
                refs = root_references(pe, 'DLL_DuelResultGetData', code_rva, code_rva, decoded)
                self.assertEqual(refs[0]['target_rva'], 0x2200)

    def test_unknown_hash_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'unknown.dll'
            path.write_bytes(sample_pe())
            with self.assertRaisesRegex(PEError, '未知 DLL'):
                analyze_dll(path)

    def test_conditional_branch_reaches_after_early_return(self):
        data = sample_pe()
        data[0x200:0x206] = b'\x75\x02\xc3\xcc\x90\xc3'
        decoded = instructions(PE(bytes(data)), 0x1000)
        self.assertEqual([ins.address for ins in decoded], [0x1000, 0x1002, 0x1004, 0x1005])

    def test_root_cross_reference_ambiguity_and_mismatch(self):
        def refs(*targets):
            return [{'target_rva': target} for target in targets]
        # 辅助全局量同样跨三函数出现，但只使用一次，不能误当统计根指针。
        candidate, evidence = resolve_root([refs(100, 200), refs(100, 200), refs(100, 100, 200)])
        self.assertEqual(candidate, 100)
        self.assertEqual(len(evidence), 4)
        for values in ([refs(100), refs(200), refs(100, 100)],
                       [refs(100, 200), refs(100, 200), refs(100, 100, 200, 200)],
                       [refs(100), refs(100), refs(100)]):
            with self.assertRaises(PEError):
                resolve_root(values)

    def test_lp_model_extracts_stride_width_and_rejects_changed_encoding(self):
        data = sample_pe()
        first = b'\x48\x8b\x05' + struct.pack('<i', 0x2200-0x1000-7)
        middle = b'\x83\xe1\x01\x48\x69\xd1\x34\x12\x00\x00'
        second_rva = 0x1000 + len(first) + len(middle)
        second = b'\x48\x8b\x0d' + struct.pack('<i', 0x2208-second_rva-7)
        code = first + middle + second + b'\x0f\xb7\x00\x33\x04\x0a\xc3'
        data[0x200:0x200 + len(code)] = code
        pe = PE(bytes(data))
        model = lp_model(pe, instructions(pe, 0x1000))
        self.assertEqual(model['mask_pointer_rva'], 0x2200)
        self.assertEqual(model['lp_pointer_rva'], 0x2208)
        self.assertEqual(model['player_stride'], 0x1234)
        self.assertEqual((model['mask_width'], model['lp_width']), (2, 4))
        # 把掩码读取改为 BYTE 后仍能反汇编，但不再满足完整数据流约定。
        data[0x200 + len(code) - 6] = 0xb6
        pe = PE(bytes(data))
        with self.assertRaises(PEError):
            lp_model(pe, instructions(pe, 0x1000))


if __name__ == '__main__':
    unittest.main()
