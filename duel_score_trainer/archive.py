"""CE 独立修改器资源包及 CETRAINER 编码；只处理字节，不执行成员。

格式依据 CE 官方 sfx/level2/main.pas 与 OpenSave.pas 的读写顺序。
"""

import hashlib
import struct
import xml.etree.ElementTree as ET
import zlib
from dataclasses import dataclass, replace
from pathlib import PureWindowsPath

MAX_UNPACKED = 256 * 1024 * 1024
TRAINER_NAME = 'CET_TRAINER.CETRAINER'


class ArchiveError(ValueError):
    """资源包格式或完整性检查失败。"""


def _inflate(data, limit=MAX_UNPACKED):
    decoder = zlib.decompressobj(-15)
    try:
        result = decoder.decompress(data, limit + 1)
        if len(result) > limit or decoder.unconsumed_tail:
            raise ArchiveError('解压数据超过大小限制')
        if not decoder.eof or decoder.unused_data:
            raise ArchiveError('压缩流被截断或含多余数据')
        return result
    except zlib.error as exc:
        raise ArchiveError('压缩流无效') from exc


def _deflate(data):
    compressor = zlib.compressobj(9, zlib.DEFLATED, -15)
    return compressor.compress(data) + compressor.flush()


def validate_xml(xml):
    if len(xml) > MAX_UNPACKED or b'<!DOCTYPE' in xml.upper() or b'<!ENTITY' in xml.upper():
        raise ArchiveError('XML 大小或文档类型不符合要求')
    try:
        root = ET.fromstring(xml)
    except (ET.ParseError, ValueError) as exc:
        raise ArchiveError('修改器 XML 无效') from exc
    if root.tag != 'CheatTable':
        raise ArchiveError('XML 根元素必须是 CheatTable')


def decode_trainer(data):
    if data.lstrip(b'\xef\xbb\xbf \r\n\t').startswith(b'<'):
        validate_xml(data)
        return data
    if len(data) < 10 or len(data) > MAX_UNPACKED:
        raise ArchiveError('CETRAINER 大小无效')
    decoded = bytearray(data)
    for i in range(2, len(decoded)):
        decoded[i] ^= decoded[i-2]
    for i in range(len(decoded)-2, -1, -1):
        decoded[i] ^= decoded[i+1]
    for i in range(len(decoded)):
        decoded[i] ^= (0xce + i) & 0xff
    if decoded[:5] != b'CHEAT':
        raise ArchiveError('不支持旧式或未知 CETRAINER 编码')
    unpacked = _inflate(bytes(decoded[5:]))
    if len(unpacked) < 4:
        raise ArchiveError('CETRAINER 缺少大小字段')
    size = struct.unpack_from('<I', unpacked)[0]
    if size != len(unpacked)-4:
        raise ArchiveError('CETRAINER XML 长度不一致')
    xml = unpacked[4:]
    validate_xml(xml)
    return xml


def encode_trainer(xml):
    validate_xml(xml)
    encoded = bytearray(b'CHEAT' + _deflate(struct.pack('<I', len(xml)) + xml))
    for i in range(len(encoded)):
        encoded[i] ^= (0xce + i) & 0xff
    for i in range(len(encoded)-1):
        encoded[i] ^= encoded[i+1]
    for i in range(len(encoded)-1, 1, -1):
        encoded[i] ^= encoded[i-2]
    return bytes(encoded)


@dataclass(frozen=True)
class Member:
    name: str
    folder: str
    data: bytes

    @property
    def path(self):
        return str(PureWindowsPath(self.folder) / self.name)


def _check_members(members):
    if not 1 <= len(members) <= 1024:
        raise ArchiveError('成员数量无效')
    seen = set()
    for member in members:
        path = PureWindowsPath(member.folder) / member.name
        if (not member.name or PureWindowsPath(member.name).name != member.name
                or path.is_absolute() or path.drive or '..' in path.parts
                or ':' in str(path) or '\0' in str(path)):
            raise ArchiveError('成员路径无效')
        key = str(path).casefold()
        if key in seen:
            raise ArchiveError('资源包存在重复成员')
        seen.add(key)


def unpack_archive(data):
    if len(data) < 5:
        raise ArchiveError('资源包被截断')
    count = struct.unpack_from('<I', data)[0]
    if not 1 <= count <= 1024:
        raise ArchiveError('成员数量无效')
    unpacked = _inflate(data[4:])
    offset = 0

    def read_field():
        nonlocal offset
        if offset + 4 > len(unpacked):
            raise ArchiveError('成员长度被截断')
        size = struct.unpack_from('<I', unpacked, offset)[0]
        offset += 4
        if offset + size > len(unpacked):
            raise ArchiveError('成员内容被截断')
        content = unpacked[offset:offset + size]
        offset += size
        return content

    result = []
    try:
        for _ in range(count):
            name, folder, content = read_field(), read_field(), read_field()
            result.append(Member(name.decode('utf-8'), folder.decode('utf-8'), content))
    except UnicodeDecodeError as exc:
        raise ArchiveError('成员路径不是 UTF-8') from exc
    if offset != len(unpacked):
        raise ArchiveError('资源包含多余成员数据')
    _check_members(result)
    return result


def pack_archive(members):
    members = list(members)
    _check_members(members)
    chunks, size = [], 0
    for member in members:
        for content in (member.name.encode('utf-8'), member.folder.encode('utf-8'), member.data):
            size += len(content) + 4
            if size > MAX_UNPACKED:
                raise ArchiveError('资源包超过大小限制')
            chunks.extend((struct.pack('<I', len(content)), content))
    return struct.pack('<I', len(members)) + _deflate(b''.join(chunks))


def replace_table(members, xml):
    encoded = encode_trainer(xml)
    found = [i for i, member in enumerate(members)
             if member.name.upper() == TRAINER_NAME and not member.folder]
    if len(found) != 1:
        raise ArchiveError('资源包中没有唯一根目录 CETRAINER')
    output = list(members)
    output[found[0]] = replace(output[found[0]], data=encoded)
    return output


def member_hashes(members):
    return {member.path: {'size': len(member.data),
                          'sha256': hashlib.sha256(member.data).hexdigest()}
            for member in members}
