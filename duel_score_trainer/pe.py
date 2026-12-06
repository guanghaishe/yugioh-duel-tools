"""带完整文件范围检查的离线 PE 读取器；不加载或执行目标文件。"""

import struct
from dataclasses import dataclass


class PEError(ValueError):
    """输入不符合本工具接受的 PE 布局。"""


@dataclass(frozen=True)
class Section:
    name: str
    rva: int
    virtual_size: int
    raw_offset: int
    raw_size: int
    flags: int


class PE:
    def __init__(self, data: bytes):
        self.data = data
        if self.take(0, 2) != b'MZ':
            raise PEError('缺少 DOS 文件头')
        nt = self.unpack('<I', 0x3c)[0]
        if self.take(nt, 4) != b'PE\0\0':
            raise PEError('缺少 PE 文件头')
        self.machine, count = self.unpack('<HH', nt + 4)
        optional_size = self.unpack('<H', nt + 20)[0]
        optional = nt + 24
        self.take(optional, optional_size)
        magic = self.unpack('<H', optional)[0]
        if magic == 0x20b:
            self.bits, directory_offset = 64, 112
            self.image_base = self.unpack('<Q', optional + 24)[0]
        elif magic == 0x10b:
            self.bits, directory_offset = 32, 96
            self.image_base = self.unpack('<I', optional + 28)[0]
        else:
            raise PEError('不支持的可选文件头')
        if optional_size < directory_offset:
            raise PEError('可选文件头被截断')
        self.image_size, self.header_size = self.unpack('<II', optional + 56)
        if not self.image_size or self.header_size > len(data):
            raise PEError('映像或文件头大小无效')
        directories = self.unpack('<I', optional + directory_offset - 4)[0]
        if directories > (optional_size - directory_offset) // 8:
            raise PEError('数据目录越界')
        self.directories = [self.unpack('<II', optional + directory_offset + 8*i)
                            for i in range(directories)]
        if not 0 < count <= 96:
            raise PEError('节数量无效')
        self.sections = []
        for i in range(count):
            pos = optional + optional_size + i*40
            name, size, rva, raw_size, raw, flags = (
                self.take(pos, 8).rstrip(b'\0').decode('ascii', 'replace'),
                *self.unpack('<IIII', pos + 8), self.unpack('<I', pos + 36)[0])
            if rva + max(size, raw_size) > self.image_size:
                raise PEError('节超出映像范围')
            self.take(raw, raw_size)
            self.sections.append(Section(name, rva, size, raw, raw_size, flags))

    def take(self, offset, size):
        if offset < 0 or size < 0 or offset > len(self.data) - size:
            raise PEError('读取超出文件边界')
        return self.data[offset:offset + size]

    def unpack(self, fmt, offset):
        return struct.unpack(fmt, self.take(offset, struct.calcsize(fmt)))

    def section_at(self, rva, size=1):
        candidates = [s for s in self.sections
                      if s.rva <= rva and rva + size <= s.rva + max(s.virtual_size, s.raw_size)]
        if len(candidates) != 1 or size < 1 or rva + size > self.image_size:
            raise PEError('RVA 没有唯一所属节')
        return candidates[0]

    def rva_to_offset(self, rva, size=1):
        if size < 1 or rva < 0 or rva + size > self.image_size:
            raise PEError('RVA 范围无效')
        if rva + size <= self.header_size:
            self.take(rva, size)
            return rva
        section = self.section_at(rva, size)
        delta = rva - section.rva
        if delta + size > section.raw_size:
            raise PEError('RVA 位于未存储的虚拟数据中')
        return section.raw_offset + delta

    def read_rva(self, rva, size):
        return self.take(self.rva_to_offset(rva, size), size)

    def cstring(self, rva, limit=4096):
        result = bytearray()
        for i in range(limit):
            value = self.read_rva(rva + i, 1)[0]
            if value == 0:
                try:
                    return result.decode('ascii')
                except UnicodeDecodeError as exc:
                    raise PEError('导出名称不是 ASCII') from exc
            result.append(value)
        raise PEError('字符串缺少结束符')

    def exports(self):
        if not self.directories or self.directories[0] == (0, 0):
            return {}
        rva, size = self.directories[0]
        if size < 40 or rva + size > self.image_size:
            raise PEError('导出目录范围无效')
        header = struct.unpack('<IIHHIIIIIII', self.read_rva(rva, 40))
        functions, names, functions_rva, names_rva, ordinals_rva = header[6:11]
        if functions > 1000000 or names > functions:
            raise PEError('导出数量无效')
        address_table = self.read_rva(functions_rva, functions*4) if functions else b''
        name_table = self.read_rva(names_rva, names*4) if names else b''
        ordinal_table = self.read_rva(ordinals_rva, names*2) if names else b''
        result = {}
        for i in range(names):
            ordinal = struct.unpack_from('<H', ordinal_table, i*2)[0]
            if ordinal >= functions:
                raise PEError('导出序号越界')
            target = struct.unpack_from('<I', address_table, ordinal*4)[0]
            name = self.cstring(struct.unpack_from('<I', name_table, i*4)[0])
            if name in result:
                raise PEError('重复导出名称')
            if rva <= target < rva + size:
                raise PEError('本工具拒绝转发导出')
            self.rva_to_offset(target)
            result[name] = target
        return result

    def follow_jump(self, rva, max_depth=8):
        """只接受模块内相对直接跳转；拒绝循环、间接跳转及跨模块目标。"""
        seen = set()
        for _ in range(max_depth + 1):
            if rva in seen:
                raise PEError('跳转形成循环')
            seen.add(rva)
            if not self.section_at(rva).flags & 0x20000000:
                raise PEError('跳转目标不是可执行节')
            opcode = self.read_rva(rva, 1)[0]
            if opcode == 0xe9:
                length, delta = 5, struct.unpack('<i', self.read_rva(rva + 1, 4))[0]
            elif opcode == 0xeb:
                length, delta = 2, struct.unpack('<b', self.read_rva(rva + 1, 1))[0]
            elif opcode == 0xff and self.read_rva(rva + 1, 1)[0] & 0x38 == 0x20:
                raise PEError('不接受间接入口跳转')
            else:
                return rva
            rva += length + delta
        raise PEError('跳转层数超过限制')

    def resources(self):
        """返回 (类型, 名称, 语言) -> 字节，不调用 Windows 加载器。"""
        if len(self.directories) <= 2 or not self.directories[2][0]:
            return {}
        root, size = self.directories[2]
        result = {}

        def relative(offset, length):
            if offset < 0 or offset + length > size:
                raise PEError('资源目录越界')
            return self.read_rva(root + offset, length)

        def walk(offset, path, seen):
            if offset in seen or len(path) > 2:
                raise PEError('资源目录循环或层级过深')
            header = relative(offset, 16)
            named, numbered = struct.unpack_from('<HH', header, 12)
            entries = relative(offset + 16, (named + numbered)*8)
            for pos in range(0, len(entries), 8):
                name, child = struct.unpack_from('<II', entries, pos)
                if name & 0x80000000:
                    string_offset = name & 0x7fffffff
                    count = struct.unpack('<H', relative(string_offset, 2))[0]
                    name = relative(string_offset + 2, count*2).decode('utf-16le')
                branch = path + (name,)
                if child & 0x80000000:
                    walk(child & 0x7fffffff, branch, seen | {offset})
                else:
                    if len(branch) != 3 or branch in result:
                        raise PEError('资源层级或名称冲突')
                    data_rva, length, _, _ = struct.unpack('<IIII', relative(child, 16))
                    result[branch] = self.read_rva(data_rva, length) if length else b''

        walk(0, (), set())
        return result
