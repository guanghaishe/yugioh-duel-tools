"""使用同一 Lua 控制器进行显式命令行验证；默认仅只读，--apply 才申请写权限。"""

import argparse
import ctypes as C
from ctypes import wintypes as W
import hashlib
import json
from pathlib import Path
import time

from .inspect_runtime import ProcessEntry, ModuleEntry, MemoryRegion
from .make_table import lua_value


class ThreadEntry(C.Structure):
    _fields_ = [('size', W.DWORD), ('usage', W.DWORD), ('tid', W.DWORD),
                ('pid', W.DWORD), ('base_priority', W.LONG),
                ('delta_priority', W.LONG), ('flags', W.DWORD)]


class Bridge:
    """只为 Lua 控制器提供本次验证所需的 CE 接口，不执行目标进程代码。"""

    STILL_ACTIVE = 259

    def __init__(self, lua, writable):
        self.lua, self.writable, self.handle, self.pid = lua, writable, None, 0
        self.controller = None
        self.diagnostics, self.last_error = [], None
        self.k = C.WinDLL('kernel32', use_last_error=True)
        self.native = {}
        declarations = {
            'CreateToolhelp32Snapshot': ([W.DWORD, W.DWORD], W.HANDLE),
            'CloseHandle': ([W.HANDLE], W.BOOL),
            'Process32FirstW': ([W.HANDLE, C.POINTER(ProcessEntry)], W.BOOL),
            'Process32NextW': ([W.HANDLE, C.POINTER(ProcessEntry)], W.BOOL),
            'Module32FirstW': ([W.HANDLE, C.POINTER(ModuleEntry)], W.BOOL),
            'Module32NextW': ([W.HANDLE, C.POINTER(ModuleEntry)], W.BOOL),
            'Thread32First': ([W.HANDLE, C.POINTER(ThreadEntry)], W.BOOL),
            'Thread32Next': ([W.HANDLE, C.POINTER(ThreadEntry)], W.BOOL),
            'OpenProcess': ([W.DWORD, W.BOOL, W.DWORD], W.HANDLE),
            'GetProcessId': ([W.HANDLE], W.DWORD),
            'GetExitCodeProcess': ([W.HANDLE, C.POINTER(W.DWORD)], W.BOOL),
            'OpenThread': ([W.DWORD, W.BOOL, W.DWORD], W.HANDLE),
            'GetProcessIdOfThread': ([W.HANDLE], W.DWORD),
            'SuspendThread': ([W.HANDLE], W.DWORD),
            'ResumeThread': ([W.HANDLE], W.DWORD),
            'VirtualQueryEx': ([W.HANDLE, C.c_void_p, C.POINTER(MemoryRegion), C.c_size_t], C.c_size_t),
            'ReadProcessMemory': ([W.HANDLE, C.c_void_p, C.c_void_p, C.c_size_t, C.POINTER(C.c_size_t)], W.BOOL),
            'WriteProcessMemory': ([W.HANDLE, C.c_void_p, C.c_void_p, C.c_size_t, C.POINTER(C.c_size_t)], W.BOOL),
        }
        for name, (args, result) in declarations.items():
            function = getattr(self.k, name)
            function.argtypes, function.restype = args, result
            if name in ['OpenThread', 'GetProcessIdOfThread', 'SuspendThread', 'ResumeThread', 'CloseHandle']:
                self.native[C.cast(function, C.c_void_p).value] = function

    def _record_error(self, operation, code, attempt):
        detail = {'操作': operation, '错误码': code, '尝试次数': attempt,
                  '说明': str(C.WinError(code))}
        self.last_error = detail
        self.diagnostics.append(detail)
        self.diagnostics[:] = self.diagnostics[-20:]

    def enumerate(self, flags, pid, record_type, first, following):
        """完整枚举成功后才交付结果；临时失败最多重试三次，不重复部分结果。"""
        for attempt in range(1, 4):
            h = self.k.CreateToolhelp32Snapshot(flags, pid)
            if h == C.c_void_p(-1).value:
                code = C.get_last_error()
                self._record_error('CreateToolhelp32Snapshot', code, attempt)
            else:
                rows, code = [], 0
                item = record_type()
                item.size = C.sizeof(item)
                try:
                    C.set_last_error(0)
                    more = getattr(self.k, first)(h, C.byref(item))
                    while more:
                        rows.append(record_type.from_buffer_copy(item))
                        C.set_last_error(0)
                        more = getattr(self.k, following)(h, C.byref(item))
                    code = C.get_last_error()
                    if code in (0, 18):  # ERROR_NO_MORE_FILES 表示正常枚举结束。
                        return rows
                    self._record_error(f'{first}/{following}', code, attempt)
                finally:
                    self.k.CloseHandle(h)
            if code not in (24, 299) or attempt == 3:
                raise C.WinError(code)
            time.sleep(0.02)
        raise RuntimeError('进程枚举未完成')

    def find_pid(self, name):
        ids = [p.pid for p in self.enumerate(2, 0, ProcessEntry, 'Process32FirstW', 'Process32NextW')
               if p.name.lower() == name.lower()]
        return ids[0] if len(ids) == 1 else 0

    def open(self, pid):
        if self.handle:
            self._ensure_releasable()
            if self.pid == pid and self.is_alive(pid):
                return True
            self.close_process()
        handle = self.k.OpenProcess(0x410 | (0x28 if self.writable else 0), False, pid)
        if not handle:
            self.handle, self.pid = None, 0
            raise C.WinError(C.get_last_error())
        self.handle, self.pid = handle, pid
        return True

    def _ensure_releasable(self):
        trainer = self.controller
        if trainer is not None and (getattr(trainer, 'pending', None) or getattr(trainer, 'rollback_failed', False)):
            raise RuntimeError('存在未恢复线程或回滚失败，禁止清理或更换游戏连接')

    def close_process(self):
        """控制器已安全收尾后才释放句柄；失败时保留原记录供重试。"""
        self._ensure_releasable()
        if self.handle and not self.k.CloseHandle(self.handle):
            raise C.WinError(C.get_last_error())
        self.handle, self.pid = None, 0

    def _bound_exit_code(self, expected_pid):
        """只查询已绑定的句柄，无法确认时返回 None。"""
        if not self.handle or self.pid != expected_pid or self.k.GetProcessId(self.handle) != expected_pid:
            return None
        code = W.DWORD()
        if not self.k.GetExitCodeProcess(self.handle, C.byref(code)):
            return None
        return code.value

    def is_alive(self, expected_pid):
        return self._bound_exit_code(expected_pid) == self.STILL_ACTIVE

    def has_exited(self, expected_pid):
        code = self._bound_exit_code(expected_pid)
        return code is not None and code != self.STILL_ACTIVE

    @staticmethod
    def hash_file(path):
        """Python Unicode 文件路径读取，返回与 Lua HASH.file 相同的二元约定。"""
        try:
            with Path(path).open('rb') as stream:
                digest = hashlib.file_digest(stream, 'sha256').hexdigest()
            return digest, None
        except OSError as error:
            code = getattr(error, 'winerror', None) or error.errno
            return None, f'无法读取 DLL 文件进行 SHA256 核对（系统错误码：{code}）'
        except (TypeError, ValueError):
            return None, 'DLL 文件路径无效，无法进行 SHA256 核对'

    def modules(self, pid):
        rows = []
        for item in self.enumerate(0x18, pid, ModuleEntry, 'Module32FirstW', 'Module32NextW'):
            rows.append(self.lua.table_from({'Name': item.name, 'Address': item.base,
                                            'PathToFile': item.path, 'Is64Bit': True}))
        return self.lua.table_from(rows)

    def regions(self):
        rows, address = [], 0
        while address < 0x800000000000:
            item = MemoryRegion()
            if not self.k.VirtualQueryEx(self.handle, address, C.byref(item), C.sizeof(item)):
                break
            next_address = (item.base or 0) + item.size
            if next_address <= address:
                raise RuntimeError('内存区域枚举未前进')
            if item.state == 0x1000:
                rows.append(self.lua.table_from({'BaseAddress': item.base, 'RegionSize': item.size,
                                                'State': item.state, 'Protect': item.protect}))
            address = next_address
            if len(rows) > 200000:
                raise RuntimeError('内存区域数量超出验证器限制')
        return self.lua.table_from(rows)

    def read(self, address, size, _as_table):
        if not 0 < size <= 0x10000:
            return None
        buffer = C.create_string_buffer(size)
        actual = C.c_size_t()
        if not self.k.ReadProcessMemory(self.handle, address, buffer, size, C.byref(actual)) or actual.value != size:
            return None
        return self.lua.table_from(buffer.raw)

    def write(self, address, values):
        if not self.writable:
            raise RuntimeError('验证器以只读模式运行，拒绝写入')
        data = bytes(values[i] for i in range(1, len(values)+1))
        buffer = C.create_string_buffer(data)
        actual = C.c_size_t()
        if not self.k.WriteProcessMemory(self.handle, address, buffer, len(data), C.byref(actual)):
            return 0
        return actual.value

    def threads(self):
        return self.lua.table_from([format(t.tid, 'X') for t in
                                   self.enumerate(4, 0, ThreadEntry, 'Thread32First', 'Thread32Next')
                                   if t.pid == self.pid])

    def address(self, name, _local):
        function = getattr(self.k, name.split('.')[-1], None)
        return C.cast(function, C.c_void_p).value if function else None

    def execute(self, address, *args):
        if address not in self.native:
            raise RuntimeError('验证器拒绝未登记的本地函数')
        return self.native[address](*args)

    def install(self):
        g = self.lua.globals()
        bindings = {'getProcessIDFromProcessName': self.find_pid, 'openProcess': self.open,
                    'getOpenedProcessID': lambda: self.pid,
                    'getOpenedProcessHandle': lambda: self.handle or 0,
                    'isOpenedProcessAlive': self.is_alive,
                    'hashTrainerFile': self.hash_file,
                    'enumModules': self.modules, 'enumMemoryRegions': self.regions,
                    'readBytes': self.read, 'writeBytes': self.write,
                    'getAddressSafe': self.address, 'executeCodeLocalEx': self.execute,
                    'getTickCount': lambda: time.monotonic_ns()//1000000,
                    '_native_threads': self.threads}
        for name, function in bindings.items():
            # Python 可调用对象在 Lua 中是 userdata；使用 Lua 包装保证 type()==function。
            g['_bridge_' + name] = function
            self.lua.execute(f'function {name}(...) return _bridge_{name}(...) end')
        self.lua.execute('''
          function createStringlist()
            return {Count=0,destroy=function() end}
          end
          function getThreadlist(list)
            local rows=_native_threads()
            list.Count=#rows
            for i,value in ipairs(rows) do list[i-1]=value end
          end
        ''')


def create_controller(manifest, log_directory, writable=False, resource_root=None):
    """GUI与命令行共用同一个控制器加载及Win32桥接入口。"""
    from lupa.lua53 import LuaRuntime
    root = Path(resource_root) if resource_root else Path(__file__).parent
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.globals().TrainerOrigin = str(Path(log_directory).resolve()) + '\\'
    log_path = Path(log_directory).resolve() / 'duel-score.log'
    log_path.parent.mkdir(parents=True, exist_ok=True)
    # Lua的标准io在Windows上不能可靠处理UTF-8目录；原生界面用Unicode文件API保存。
    lua.globals()._persist_log = lambda data: log_path.write_text(data, encoding='utf-8')
    lua.execute('function persistTrainerLog(data) return _persist_log(data) end')
    bridge = Bridge(lua, writable)
    bridge.install()
    source = ('local CONFIG=' + lua_value(manifest) + '\nlocal HASH=(function()\n'
              + (root/'sha256.lua').read_text(encoding='utf-8') + '\nend)()\n'
              + (root/'trainer.lua').read_text(encoding='utf-8'))
    try:
        trainer = lua.execute(source)
    except Exception:
        bridge.close_process()
        raise
    bridge.controller = trainer
    return bridge, trainer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--profile', type=Path, help='可选的最小字段验证配置')
    parser.add_argument('--apply', action='store_true', help='显式执行已验证字段；会改变本场决斗')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding='utf-8'))
    if args.profile:
        profile = json.loads(args.profile.read_text(encoding='utf-8'))
        if profile.get('dll_sha256') != manifest['dll']['sha256']:
            raise ValueError('字段配置与当前 DLL 版本不匹配')
        manifest['profile'] = profile
    bridge, trainer = create_controller(manifest, args.output.parent, args.apply)
    result = {'模式': '本场写入验证' if args.apply else '只读验证', '连接成功': False, '执行成功': False}
    try:
        result['连接成功'] = trainer.connect()
        if result['连接成功']:
            ok, snapshot = trainer.diagnose()
            result['诊断成功'] = ok
            if ok:
                result['写入前生命值'] = [snapshot.lp[i] for i in [1, 2]]
            if args.apply and ok:
                result['执行成功'] = trainer.apply()
                if trainer.quality_count is not None:
                    result['本场品质UID数'] = trainer.quality_count
            if not trainer.close():
                result['需要人工恢复'] = True
        result['日志'] = list(trainer.logs.values())
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps(result, ensure_ascii=False, indent=2))
    finally:
        if bridge.handle and not trainer.pending and not trainer.rollback_failed:
            bridge.close_process()
    if trainer.pending:
        # 暂停句柄不能因验证器退出而丢失，保留进程以供原控制器重试恢复。
        print('存在未恢复的线程状态，保留验证器现场。请勿关闭此进程。', flush=True)
        while trainer.pending:
            try:
                action = input('输入 r 重试归还本工具的暂停计数；回滚失败时须保留现场并重启游戏：')
            except EOFError:
                # 无交互输入的受控验证不能丢弃暂停句柄。
                time.sleep(1)
                continue
            if action.strip().lower() == 'r':
                trainer.retry_resume()


if __name__ == '__main__':
    main()
