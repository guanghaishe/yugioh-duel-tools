"""校验原文件后，在工作区内复制启动器并替换脚本资源；不执行 EXE。"""

import argparse
import ctypes
import hashlib
import json
import os
import shutil
import tempfile
from ctypes import wintypes
from pathlib import Path

from .archive import (
    TRAINER_NAME,
    ArchiveError,
    decode_trainer,
    member_hashes,
    pack_archive,
    replace_table,
    unpack_archive,
)
from .pe import PE

SOURCE_SHA256 = frozenset({
    'aaeb1d108c900bcbd243b85e22a924c872e69e8f66cc716ae5451be7b0d143d3',
    'cb1ad55be11daa49b178929584874fb72a8138f03af171ac910372cd79c384e7',
})
WORKSPACE = Path(__file__).resolve().parent.parent


def workspace_path(path):
    resolved = Path(path).resolve()
    if not resolved.is_relative_to(WORKSPACE):
        raise ArchiveError('新表格及输出文件必须位于当前工作区内')
    return resolved


def trainer_resource(data):
    resources = PE(data).resources()
    keys = [key for key in resources if key[0:2] == (10, 'ARCHIVE')]
    if len(keys) != 1:
        raise ArchiveError('启动器没有唯一 ARCHIVE 资源')
    key = keys[0]
    return key, resources, unpack_archive(resources[key])


def update_resource(path, key, data):
    if os.name != 'nt':
        raise ArchiveError('独立 EXE 资源打包需要 Windows')
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    begin = kernel.BeginUpdateResourceW
    begin.argtypes, begin.restype = [wintypes.LPCWSTR, wintypes.BOOL], wintypes.HANDLE
    update = kernel.UpdateResourceW
    update.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p,
                       wintypes.WORD, ctypes.c_void_p, wintypes.DWORD]
    update.restype = wintypes.BOOL
    end = kernel.EndUpdateResourceW
    end.argtypes, end.restype = [wintypes.HANDLE, wintypes.BOOL], wintypes.BOOL
    handle = begin(str(path), False)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    committed = False
    name = ctypes.create_unicode_buffer(key[1])
    content = ctypes.create_string_buffer(data)
    try:
        if not update(handle, ctypes.c_void_p(key[0]), ctypes.cast(name, ctypes.c_void_p),
                      key[2], content, len(data)):
            raise ctypes.WinError(ctypes.get_last_error())
        # EndUpdateResource 即使失败也关闭句柄，不能再次使用相同句柄。
        committed = True
        if not end(handle, False):
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        if not committed:
            end(handle, True)


def build_trainer(source_trainer, table, output):
    source, table, output = Path(source_trainer).resolve(), workspace_path(table), workspace_path(output)
    if source == output or source == table or output == table:
        raise ArchiveError('输入与输出路径不能相同')
    report_path = output.with_suffix(output.suffix + '.manifest.json')
    if output.exists() or report_path.exists():
        raise ArchiveError('输出已存在；请指定新名称以保留原交付物')
    original = source.read_bytes()
    original_hash = hashlib.sha256(original).hexdigest()
    if original_hash not in SOURCE_SHA256:
        raise ArchiveError('原修改器哈希不在已分析允许列表内')
    xml = decode_trainer(table.read_bytes())
    key, source_resources, members = trainer_resource(original)
    replacement = replace_table(members, xml)
    archive = pack_archive(replacement)
    if unpack_archive(archive) != replacement:
        raise ArchiveError('内存资源包往返校验失败')
    output.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix='trainer-build-', suffix='.exe', dir=output.parent)
    os.close(descriptor)
    temporary = Path(temporary)
    try:
        shutil.copyfile(source, temporary)
        # 再确认复制内容，排除校验后输入文件发生变化的情况。
        if hashlib.sha256(temporary.read_bytes()).hexdigest() != original_hash:
            raise ArchiveError('复制期间原文件发生变化')
        update_resource(temporary, key, archive)
        rebuilt = temporary.read_bytes()
        rebuilt_key, resources, rebuilt_members = trainer_resource(rebuilt)
        if rebuilt_key != key or rebuilt_members != replacement:
            raise ArchiveError('输出 EXE 成员与预期不一致')
        if {k: v for k, v in resources.items() if k != key} != {
                k: v for k, v in source_resources.items() if k != key}:
            raise ArchiveError('输出 EXE 的其他资源被意外修改')
        old_hashes, new_hashes = member_hashes(members), member_hashes(rebuilt_members)
        for member in rebuilt_members:
            if member.name.upper() != TRAINER_NAME and old_hashes[member.path] != new_hashes[member.path]:
                raise ArchiveError('引擎或运行库哈希发生变化')
        trainer = next(m for m in rebuilt_members if m.name.upper() == TRAINER_NAME)
        if decode_trainer(trainer.data) != xml:
            raise ArchiveError('输出 EXE 的 XML 往返校验失败')
        if hashlib.sha256(source.read_bytes()).hexdigest() != original_hash:
            raise ArchiveError('原文件在构建期间发生变化')
        report = {'source_sha256': original_hash,
                  'output_sha256': hashlib.sha256(rebuilt).hexdigest(),
                  'table_sha256': hashlib.sha256(xml).hexdigest(),
                  'resource_key': list(key), 'source_members': old_hashes,
                  'output_members': new_hashes,
                  'verification': '离线完整性与往返校验通过；未执行程序，未验证实际游戏功能'}
        # Windows rename 不覆盖已存在目标，避免并发构建覆盖另一份交付物。
        temporary.rename(output)
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        return report
    finally:
        if temporary.exists():
            temporary.unlink()


def main():
    parser = argparse.ArgumentParser(description='在工作区复制并重建 CE 独立修改器')
    parser.add_argument('--source-trainer', required=True, type=Path)
    parser.add_argument('--table', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    build_trainer(args.source_trainer, args.table, args.output)
    print('已完成离线构建及完整性检查：' + str(args.output))


if __name__ == '__main__':
    main()
