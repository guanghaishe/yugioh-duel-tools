"""只读采集当前游戏的数据快照，不申请写入权限。"""

import argparse
import ctypes as C
import hashlib
import json
import os
import struct
from ctypes import wintypes as W
from datetime import datetime
from pathlib import Path


class ProcessEntry(C.Structure):
    _fields_ = [("size", W.DWORD), ("usage", W.DWORD), ("pid", W.DWORD),
                ("heap", C.c_size_t), ("module", W.DWORD), ("threads", W.DWORD),
                ("parent", W.DWORD), ("priority", W.LONG), ("flags", W.DWORD),
                ("name", W.WCHAR * 260)]


class ModuleEntry(C.Structure):
    _fields_ = [("size", W.DWORD), ("module_id", W.DWORD), ("pid", W.DWORD),
                ("global_usage", W.DWORD), ("process_usage", W.DWORD),
                ("base", C.c_void_p), ("image_size", W.DWORD), ("handle", W.HMODULE),
                ("name", W.WCHAR * 256), ("path", W.WCHAR * 260)]


class MemoryRegion(C.Structure):
    _fields_ = [("base", C.c_void_p), ("allocation_base", C.c_void_p),
                ("allocation_protect", W.DWORD), ("partition", W.WORD),
                ("size", C.c_size_t), ("state", W.DWORD), ("protect", W.DWORD),
                ("kind", W.DWORD)]


def collect(slot_rva: int, count: int = 0x500) -> dict:
    if os.name != "nt" or C.sizeof(C.c_void_p) != 8:
        raise RuntimeError("需要 64 位 Windows Python")
    if not 0 < slot_rva < 0x10000000 or not 1 <= count <= 0x1000:
        raise ValueError("地址或读取长度超出诊断范围")
    k = C.WinDLL("kernel32", use_last_error=True)
    k.CreateToolhelp32Snapshot.argtypes = [W.DWORD, W.DWORD]
    k.CreateToolhelp32Snapshot.restype = W.HANDLE
    k.CloseHandle.argtypes = [W.HANDLE]
    k.Process32FirstW.argtypes = k.Process32NextW.argtypes = [W.HANDLE, C.POINTER(ProcessEntry)]
    k.Module32FirstW.argtypes = k.Module32NextW.argtypes = [W.HANDLE, C.POINTER(ModuleEntry)]
    k.OpenProcess.argtypes = [W.DWORD, W.BOOL, W.DWORD]
    k.OpenProcess.restype = W.HANDLE
    k.ReadProcessMemory.argtypes = [W.HANDLE, C.c_void_p, C.c_void_p, C.c_size_t, C.POINTER(C.c_size_t)]
    k.VirtualQueryEx.argtypes = [W.HANDLE, C.c_void_p, C.POINTER(MemoryRegion), C.c_size_t]
    k.VirtualQueryEx.restype = C.c_size_t
    invalid = C.c_void_p(-1).value

    def snapshot(flags, pid):
        h = k.CreateToolhelp32Snapshot(flags, pid)
        if h == invalid:
            raise C.WinError(C.get_last_error())
        return h

    ps = snapshot(2, 0)
    p = ProcessEntry()
    p.size = C.sizeof(p)
    ids = []
    try:
        more = k.Process32FirstW(ps, C.byref(p))
        while more:
            if p.name.lower() == "dlpc.exe":
                ids.append(p.pid)
            more = k.Process32NextW(ps, C.byref(p))
    finally:
        k.CloseHandle(ps)
    if len(ids) != 1:
        raise RuntimeError(f"需要恰好一个 dlpc.exe，当前数量：{len(ids)}")
    ms = snapshot(0x18, ids[0])
    m = ModuleEntry()
    m.size = C.sizeof(m)
    modules = []
    try:
        more = k.Module32FirstW(ms, C.byref(m))
        while more:
            if m.name.lower() == "duel.dll":
                modules.append((m.base, m.image_size, m.path))
            more = k.Module32NextW(ms, C.byref(m))
    finally:
        k.CloseHandle(ms)
    if len(modules) != 1:
        raise RuntimeError("未找到唯一的 duel.dll，可能尚未进入游戏")
    base, image_size, path = modules[0]
    if slot_rva + 8 > image_size:
        raise ValueError("指针位置超出模块范围")
    h = k.OpenProcess(0x410, False, ids[0])  # 仅查询和读取，不含写入权限。
    if not h:
        raise C.WinError(C.get_last_error())
    try:
        def read(address, size):
            if (not isinstance(address, int) or not 0x10000 <= address <= 0x7fffffffffff
                    or not isinstance(size, int) or not 1 <= size <= 1024*1024
                    or address+size-1 > 0x7fffffffffff):
                raise RuntimeError('读取范围无效或超出只读采样限制')
            current = address
            while current < address + size:
                r = MemoryRegion()
                if not k.VirtualQueryEx(h, current, C.byref(r), C.sizeof(r)):
                    raise C.WinError(C.get_last_error())
                if (r.state != 0x1000 or r.protect & 0x101
                        or r.protect & 0xff not in (2, 4, 8, 0x20, 0x40, 0x80)):
                    raise RuntimeError(f"不可读取的内存区域：{current:#x}")
                end = r.base + r.size
                if end <= current:
                    raise RuntimeError("内存区域范围无效")
                current = min(end, address + size)
            buf = C.create_string_buffer(size)
            actual = C.c_size_t()
            if not k.ReadProcessMemory(h, address, buf, size, C.byref(actual)) or actual.value != size:
                raise C.WinError(C.get_last_error())
            return buf.raw

        observed = {}

        def observe(address, size):
            value = read(address, size)
            if address in observed and observed[address] != value:
                raise RuntimeError('采样期间指针或上下文变化，请重新采集')
            observed[address] = value
            return value

        pointer = struct.unpack("<Q", observe(base + slot_rva, 8))[0]
        data = read(pointer, count) if pointer else b""
        result = {"采集时间": datetime.now().astimezone().isoformat(), "进程ID": ids[0],
                "DLL路径": path, "DLL_SHA256": hashlib.sha256(Path(path).read_bytes()).hexdigest(),
                "模块基址": hex(base), "指针位置RVA": hex(slot_rva), "结构地址": hex(pointer),
                "读取长度": len(data), "结构字节": data.hex(), "权限": "仅查询与读取"}
        manifest_path = Path(__file__).with_name('manifest.json')
        if manifest_path.is_file():
            manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
            model = manifest.get('lp_model')
            if model and manifest['dll']['sha256'] == result['DLL_SHA256']:
                mask_pointer = struct.unpack('<Q', observe(base + model['mask_pointer_rva'], 8))[0]
                lp_pointer = struct.unpack('<Q', observe(base + model['lp_pointer_rva'], 8))[0]
                if mask_pointer and lp_pointer:
                    key = struct.unpack('<H', observe(mask_pointer, 2))[0]
                    values = [struct.unpack('<I', read(lp_pointer + i*model['player_stride'], 4))[0] ^ key
                              for i in [0, 1]]
                    result['生命值'] = values
                    result['生命值掩码指针'] = hex(mask_pointer)
                    result['生命值数据指针'] = hex(lp_pointer)
                    for name, context in manifest.get('context_model', {}).items():
                        context_pointer = struct.unpack('<Q', observe(base + context['pointer_rva'], 8))[0]
                        value = struct.unpack('<I', observe(context_pointer + context['offset'], 4))[0]
                        result['上下文_' + name] = value & context.get('index_mask', 0xFFFFFFFF)
                        if name == 'result':
                            result['决斗结果原始值'] = value
            rare = manifest.get('rare_model')
            if rare and manifest['dll']['sha256'] == result['DLL_SHA256']:
                rare_pointer = struct.unpack('<Q', observe(base + rare['pointer_rva'], 8))[0]
                if rare_pointer:
                    values = struct.unpack('<' + str(rare['capacity']) + 'Q',
                                           read(rare_pointer, rare['capacity_bytes']))
                    result['品质表地址'] = hex(rare_pointer)
                    result['品质表非零项'] = [[i, v] for i, v in enumerate(values) if v]
        for address, expected in observed.items():
            if read(address, len(expected)) != expected:
                raise RuntimeError('采样结束时指针、掩码或决斗上下文变化，整份快照已拒绝')
        return result
    finally:
        k.CloseHandle(h)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--slot-rva", type=lambda v: int(v, 0), required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = collect(args.slot_rva)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "结构字节"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
