"""在 Lua 5.3 中模拟 CE/Win32 边界，验证拒绝条件与线程计数归还。"""

import hashlib
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from lupa.lua53 import LuaRuntime

from duel_score_trainer.make_table import generate, lua_value
from duel_score_trainer.windows_gui import load_manifest

ROOT = Path(__file__).resolve().parents[1]


MOCK = r'''
M={pid=123, opened=0, memory={}, reads=0, writes=0, suspended=0, resumed=0, closed=0,
   counts={[10]=0,[11]=2,[12]=0}, thread_calls=0, threads={10,11}, speed_calls={}}
local function put(address,value,width)
  for i=0,width-1 do M.memory[address+i]=(value>>(i*8))&255 end
end
M.put=put
put(0x100100,0x200000,8); put(0x100108,0x300000,8); put(0x100110,0x400000,8)
put(0x300000,0x1234,2); put(0x400000,4000 ~ 0x1234,4); put(0x400020,4000 ~ 0x1234,4)
put(0x200030,7,4); put(0x200034,9,2)
put(0x400100,1,4); put(0x400104,4,4); put(0x300004,0,4)
M.memory[0x100010]=0x90; M.memory[0x100011]=0xc3; M.memory[0x100020]=0x90
function getProcessIDFromProcessName(name) return M.pid end
function openProcess(pid) M.opened=pid; return true end
function getOpenedProcessID() return M.opened end
function getOpenedProcessHandle() return M.process_handle or 0x9000 end
function getTickCount() return M.ticks or 0 end
function enumModules(pid)
  return {{Name='duel.dll',Address=0x100000,PathToFile=[[C:\game\duel.dll]],Is64Bit=true}}
end
function enumMemoryRegions()
  return {{BaseAddress=0x10000,RegionSize=0x800000,State=0x1000,Protect=M.protect or 4}}
end
function readBytes(address,size,as_table)
  M.reads=M.reads+1
  local bytes={}
  for i=1,size do bytes[i]=M.memory[address+i-1] or 0 end
  return bytes
end
function writeBytes(address,bytes)
  M.writes=M.writes+1
  if M.timeout_write==M.writes then M.ticks=3000 end
  if M.fail_always and address==0x200030 then error('模拟持续写入失败') end
  if M.fail_write==M.writes then
    M.memory[address]=bytes[1]
    return 1
  end
  for i,byte in ipairs(bytes) do M.memory[address+i-1]=byte end
  return #bytes
end
function speedhack_setSpeed(value) table.insert(M.speed_calls,value) end
local addresses={OpenThread=0x700001,GetProcessIdOfThread=0x700002,SuspendThread=0x700003,
                 ResumeThread=0x700004,CloseHandle=0x700005}
function getAddressSafe(name,local_target) return addresses[name:match('%.(.+)$')] end
function executeCodeLocalEx(address,a,b,c)
  if address==addresses.OpenThread then
    if M.fail_open==c then return 0 end
    return c+0x1000
  end
  local tid=a-0x1000
  if address==addresses.GetProcessIdOfThread then return M.wrong_thread==tid and 456 or 123 end
  if address==addresses.SuspendThread then
    if M.fail_suspend==tid then return 0xffffffff end
    local old=M.counts[tid]; M.counts[tid]=old+1; M.suspended=M.suspended+1
    if M.change_root then put(0x100100,0x210000,8) end
    if M.change_signature then put(0x100010,0xcc,1) end
    if M.timeout_suspend then M.ticks=3000 end
    return old
  end
  if address==addresses.ResumeThread then
    if M.fail_resume==tid then return 0xffffffff end
    local old=M.counts[tid]; M.counts[tid]=old-1; M.resumed=M.resumed+1; return old
  end
  if address==addresses.CloseHandle then
    if M.fail_close==tid then return 0 end
    M.closed=M.closed+1; return 1
  end
  error('未知模拟 API')
end
function createStringlist() return {Count=0,destroy=function() end} end
function getThreadlist(list)
  M.thread_calls=M.thread_calls+1
  local threads=M.threads
  if M.new_thread and M.thread_calls>=2 then threads={10,11,12} end
  if M.unstable then
    local tid=20+M.thread_calls
    M.counts[tid]=0
    threads={10,11,tid}
  end
  list.Count=#threads
  for i,tid in ipairs(threads) do list[i-1]=string.format('%X',tid) end
end
-- 日志单独模拟，测试不会向项目根目录生成运行日志。
local original_open=io.open
io.open=function(path,mode)
  if path:find('duel-score.log',1,true) then
    return {write=function() end,close=function() end}
  end
  return original_open(path,mode)
end
'''


def config(profile=True):
    result = {
        'schema_version': 1, 'dll': {'sha256': 'a'*64},
        'functions': {'getter': {'signature_rva': 0x10, 'signature_hex': '90 C3'}},
        'root_pointer': {'rva': 0x100, 'references': [
            {'instruction_rva': 0x20, 'bytes': '90', 'export': 'DLL_SetWorkMemory'}]},
        'lp_model': {'mask_pointer_rva': 0x108, 'lp_pointer_rva': 0x110,
                     'mask_width': 2, 'lp_width': 4, 'encoding': 'xor', 'player_stride': 0x20},
        'context_model': {
            'turn_number': {'pointer_rva': 0x110, 'offset': 0x100, 'width': 4},
            'phase': {'pointer_rva': 0x110, 'offset': 0x104, 'width': 4},
            'result': {'pointer_rva': 0x108, 'offset': 0x4c0, 'width': 4},
            'finish': {'pointer_rva': 0x108, 'offset': 0x4c4, 'width': 4},
            'local_player': {'pointer_rva': 0x108, 'offset': 4, 'width': 4, 'index_mask': 1},
        },
    }
    if profile:
        result['profile'] = {
            'status': '运行时只读验证完成', 'lp_verified': True,
            'fields': [{'offset': 0x30, 'width': 4, 'value': 123, 'name': '已验证统计一'},
                       {'offset': 0x34, 'width': 2, 'value': 456, 'name': '已验证统计二'}],
        }
    return result


class LuaTests(unittest.TestCase):
    def quality_manifest(self, minimum=15):
        manifest = config()
        # 模拟统计字段放在真实布局范围，避免与品质位图重叠。
        manifest['profile']['fields'] = [{'offset': 0x15c, 'width': 4, 'value': 20000,
                                         'name': '单次伤害', 'status': '功能实测完成'}]
        manifest['profile']['quality'] = {'minimum_count': minimum, 'value': 3,
                                        'status': '运行时只读验证完成'}
        manifest['rare_model'] = {'pointer_rva': 0x118, 'element_width': 8,
                                  'index_scale': 8, 'capacity': 512, 'capacity_bytes': 4096}
        manifest['statistics_layout'] = {'bitmaps_offset': 0x28, 'bitmaps_second_offset': 0xa8,
                                         'bitmaps_size': 64, 'bitmaps_player_stride': 64}
        return manifest

    def setup_runtime(self, manifest=None, before=''):
        lua = LuaRuntime(unpack_returned_tuples=True)
        lua.execute(MOCK)
        lua.execute(before)
        script = ('local CONFIG=' + lua_value(manifest or config()) + '\n'
                  + "local HASH={file=function() return M.bad_hash and string.rep('b',64) or string.rep('a',64) end}\n"
                  + (ROOT/'trainer.lua').read_text(encoding='utf-8'))
        trainer = lua.execute(script)
        return lua, trainer, lua.globals().M

    def test_sha256_reference_vectors(self):
        lua = LuaRuntime(unpack_returned_tuples=True)
        module = lua.execute((ROOT/'sha256.lua').read_text(encoding='utf-8'))
        for value in ('', 'abc', '中文验证', 'a'*1000):
            self.assertEqual(module.digest(value), hashlib.sha256(value.encode()).hexdigest())

    def test_hash_and_loaded_signature_rejected(self):
        for before in ('M.bad_hash=true', 'M.memory[0x100010]=0xcc', 'M.memory[0x100020]=0xcc'):
            _lua, trainer, state = self.setup_runtime(before=before)
            self.assertFalse(trainer.connect())
            self.assertFalse(trainer.apply())
            self.assertEqual(state.writes, 0)

    def test_changed_export_jump_rejected_even_when_body_is_original(self):
        manifest = config()
        manifest['functions']['getter'].update(entry_rva=0x40, entry_signature_hex='E9 00 00 00 00')
        _lua, trainer, state = self.setup_runtime(manifest)
        self.assertFalse(trainer.connect())
        self.assertIn('getter 入口', trainer.wait_message)
        self.assertFalse(trainer.apply())
        self.assertEqual(state.writes, 0)

    def test_signature_diagnostics_distinguish_body_and_root_reference(self):
        for address, location in ((0x100010, 'getter 函数体'),
                                  (0x100020, 'DLL_SetWorkMemory 根指针引用')):
            with self.subTest(location=location):
                _lua, trainer, state = self.setup_runtime(before=f'M.put({address},0xcc,1)')
                self.assertFalse(trainer.connect())
                self.assertEqual(trainer.connection_code, 'signature_mismatch')
                self.assertEqual(trainer.wait_state, 'blocked')
                self.assertIn(location, trainer.wait_message)
                self.assertIn('关闭其他修改器并重启游戏', trainer.wait_message)
                self.assertIn(location, list(trainer.logs.values())[-1])
                self.assertEqual(state.writes, 0)

    def test_runtime_signature_change_disconnects_before_further_reads(self):
        for action in ('diagnose', 'apply', 'auto_tick'):
            with self.subTest(action=action):
                lua, trainer, state = self.setup_runtime()
                self.assertTrue(trainer.connect())
                lua.execute('M.put(0x100010,0xcc,1)')
                getattr(trainer, action)()
                self.assertFalse(trainer.connected)
                self.assertEqual(trainer.connection_code, 'signature_mismatch')
                self.assertEqual(trainer.wait_state, 'blocked')
                self.assertIn('getter 函数体', trainer.wait_message)
                self.assertEqual(state.writes, 0)
                reads_after_detection = state.reads
                trainer.diagnose()
                trainer.apply()
                self.assertEqual(trainer.auto_tick(), (False, False))
                self.assertEqual(state.reads, reads_after_detection)

    def test_signature_change_after_pause_resumes_threads_without_writing(self):
        _lua, trainer, state = self.setup_runtime(before='M.change_signature=true')
        self.assertTrue(trainer.connect())
        self.assertFalse(trainer.apply())
        self.assertFalse(trainer.connected)
        self.assertEqual(trainer.connection_code, 'signature_mismatch')
        self.assertEqual(state.writes, 0)
        self.assertEqual((state.suspended, state.resumed, state.closed), (2, 2, 2))
        self.assertIsNone(trainer.pending)

    def test_missing_export_jump_signature_refuses_old_manifest(self):
        manifest = config()
        manifest['functions']['getter']['entry_rva'] = 0x40
        _lua, trainer, state = self.setup_runtime(manifest)
        self.assertFalse(trainer.connect())
        self.assertEqual(state.writes, 0)

    def test_same_pid_with_replaced_connection_handle_rejected(self):
        lua, trainer, state = self.setup_runtime()
        self.assertTrue(trainer.connect())
        lua.execute('M.process_handle=0x9001')
        self.assertFalse(trainer.apply())
        self.assertFalse(trainer.connected)
        self.assertEqual(state.writes, 0)
        self.assertEqual(state.suspended, 0)

    def test_pause_timeout_before_writes_restores_owned_counts(self):
        _lua, trainer, state = self.setup_runtime(before='M.timeout_suspend=true')
        self.assertTrue(trainer.connect())
        self.assertFalse(trainer.apply())
        self.assertEqual(state.writes, 0)
        self.assertEqual(state.suspended, state.resumed)
        self.assertEqual(state.counts[10], 0)
        self.assertEqual(state.counts[11], 2)
        self.assertIsNone(trainer.pending)

    def test_pause_timeout_during_commit_rolls_back_without_deadline_block(self):
        lua, trainer, state = self.setup_runtime(before='M.timeout_write=2')
        self.assertTrue(trainer.connect())
        self.assertFalse(trainer.apply())
        self.assertEqual(lua.eval('M.memory[0x200030]'), 7)
        self.assertEqual(lua.eval('M.memory[0x200034]'), 9)
        self.assertEqual(state.resumed, state.suspended)
        self.assertIsNone(trainer.pending)
        self.assertFalse(trainer.busy)
        self.assertFalse(trainer.rolling_back)

    def test_memory_range_cannot_cross_user_address_limit(self):
        _lua, trainer, state = self.setup_runtime(before='M.put(0x100100,0x7ffffffffffe,8)')
        self.assertTrue(trainer.connect())
        self.assertFalse(trainer.apply())
        self.assertEqual(state.writes, 0)

    def test_without_profile_readonly_diagnosis_and_no_write(self):
        _lua, trainer, state = self.setup_runtime(config(False))
        self.assertTrue(trainer.connect())
        ok, snapshot = trainer.diagnose()
        self.assertTrue(ok)
        self.assertEqual(snapshot.lp[1], 4000)
        self.assertEqual(snapshot.root, 0x200000)
        self.assertFalse(trainer.apply())
        self.assertEqual(state.writes, 0)
        self.assertEqual(state.suspended, 0)

    def test_unverified_field_refuses_entire_transaction(self):
        manifest = config()
        manifest['profile']['fields'][1]['status'] = '静态定位完成'
        _lua, trainer, state = self.setup_runtime(manifest)
        self.assertTrue(trainer.connect())
        self.assertFalse(trainer.apply())
        self.assertEqual(state.writes, 0)

    def test_success_suspends_new_thread_and_restores_previous_counts(self):
        lua, trainer, state = self.setup_runtime(before='M.new_thread=true')
        self.assertTrue(trainer.connect())
        self.assertTrue(trainer.apply())
        self.assertEqual(state.writes, 4)
        self.assertEqual((state.suspended, state.resumed, state.closed), (3, 3, 3))
        self.assertEqual((state.counts[10], state.counts[11], state.counts[12]), (0, 2, 0))
        self.assertIsNone(trainer.pending)
        self.assertEqual(lua.eval('M.memory[0x200030]'), 123)
        self.assertEqual(lua.eval('(M.memory[0x400000] | (M.memory[0x400001]<<8)) ~ 0x1234'), 8000)

    def test_write_failure_rolls_back_and_resumes(self):
        lua, trainer, state = self.setup_runtime(before='M.fail_write=2')
        self.assertTrue(trainer.connect())
        self.assertFalse(trainer.apply())
        self.assertEqual(lua.eval('M.memory[0x200030]'), 7)
        self.assertEqual(lua.eval('M.memory[0x200034]'), 9)
        self.assertEqual(state.resumed, state.suspended)
        self.assertIsNone(trainer.pending)

    def test_root_change_while_suspending_refuses_without_writing(self):
        _lua, trainer, state = self.setup_runtime(before='M.change_root=true')
        self.assertTrue(trainer.connect())
        self.assertFalse(trainer.apply())
        self.assertEqual(state.writes, 0)
        self.assertEqual(state.resumed, state.suspended)

    def test_thread_pid_mismatch_and_suspend_failure_restore_owned_counts(self):
        for before in ('M.wrong_thread=11', 'M.fail_suspend=11', 'M.fail_open=11', 'M.unstable=true'):
            _lua, trainer, state = self.setup_runtime(before=before)
            self.assertTrue(trainer.connect())
            self.assertFalse(trainer.apply())
            self.assertEqual(state.writes, 0)
            self.assertEqual(state.resumed, state.suspended)
            self.assertEqual(state.counts[10], 0)
            self.assertEqual(state.counts[11], 2)
            self.assertIsNone(trainer.pending)

    def test_rollback_failure_keeps_paused_and_does_not_resume_on_close(self):
        _lua, trainer, state = self.setup_runtime(before='M.fail_always=true')
        self.assertTrue(trainer.connect())
        self.assertFalse(trainer.apply())
        self.assertTrue(trainer.rollback_failed)
        self.assertIsNotNone(trainer.pending)
        self.assertEqual(state.resumed, 0)
        self.assertFalse(trainer.close())
        self.assertEqual(state.resumed, 0)

    def test_resume_failure_retains_handle_and_retry_only_pending_count(self):
        lua, trainer, state = self.setup_runtime(before='M.fail_resume=11')
        self.assertTrue(trainer.connect())
        self.assertFalse(trainer.apply())
        self.assertIsNotNone(trainer.pending)
        self.assertEqual(state.counts[10], 0)
        self.assertEqual(state.counts[11], 3)
        lua.execute('M.fail_resume=nil')
        self.assertTrue(trainer.retry_resume())
        self.assertEqual(state.counts[11], 2)
        self.assertEqual(state.resumed, 2)
        self.assertIsNone(trainer.pending)

    def test_guard_page_and_pid_change_no_write_or_new_process_speed_reset(self):
        lua, trainer, state = self.setup_runtime()
        self.assertTrue(trainer.connect())
        self.assertTrue(trainer.set_speed(True))
        lua.execute('M.pid=456; M.opened=456')
        self.assertFalse(trainer.apply())
        self.assertTrue(trainer.close())
        self.assertEqual(len(state.speed_calls), 1)
        self.assertEqual(state.writes, 0)
        lua, trainer, state = self.setup_runtime()
        self.assertTrue(trainer.connect())
        lua.execute('M.protect=0x104')
        self.assertFalse(trainer.apply())
        self.assertEqual(state.writes, 0)

    def test_resume_counter_conflict_never_returns_count_twice(self):
        lua, trainer, state = self.setup_runtime(before='M.fail_resume=11')
        self.assertTrue(trainer.connect())
        self.assertFalse(trainer.apply())
        lua.execute('M.fail_resume=nil; M.counts[11]=4')
        self.assertFalse(trainer.retry_resume())
        self.assertEqual(state.counts[11], 3)
        resumed = state.resumed
        self.assertFalse(trainer.retry_resume())
        self.assertEqual(state.resumed, resumed)
        self.assertIsNotNone(trainer.pending)

    def test_close_handle_retry_does_not_repeat_resume(self):
        lua, trainer, state = self.setup_runtime(before='M.fail_close=11')
        self.assertTrue(trainer.connect())
        self.assertFalse(trainer.apply())
        self.assertEqual(state.resumed, 2)
        lua.execute('M.fail_close=nil')
        self.assertTrue(trainer.retry_resume())
        self.assertEqual(state.resumed, 2)
        self.assertEqual(state.closed, 2)

    def test_gui_starts_disconnected_and_no_profile_remains_disabled(self):
        gui = '''
caFree=2; caNone=0
local function control()
  return {Lines={},destroy=function() end,show=function() end}
end
createForm=control; createButton=control; createCheckBox=control
createLabel=control; createMemo=control; createTimer=control; createHotkey=control
'''
        _lua, trainer, state = self.setup_runtime(config(False), before=gui)
        self.assertEqual(trainer.ui.form.Caption, '评分修改器修复版（验证中）')
        self.assertFalse(trainer.ui.apply.Enabled)
        self.assertFalse(trainer.ui.mirror.Enabled)
        self.assertEqual(state.opened, 0)
        self.assertTrue(trainer.ui.connect.OnClick())
        self.assertFalse(trainer.ui.apply.Enabled)
        self.assertFalse(trainer.ui.apply.OnClick())
        self.assertEqual(state.writes, 0)

    def test_closing_generated_gui_exits_standalone_engine(self):
        gui = '''
caFree=2; caNone=0
local function control() return {Lines={},destroy=function() end,show=function() end} end
createForm=control; createButton=control; createCheckBox=control
createLabel=control; createMemo=control; createTimer=control; createHotkey=control
function closeCE() M.engine_closed=true end
'''
        _lua, trainer, state = self.setup_runtime(config(False), before=gui)
        self.assertEqual(trainer.ui.form.OnClose(), 2)
        self.assertTrue(state.engine_closed)
        self.assertTrue(trainer.closed)

    def test_initial_lp_hint_is_separate_from_current_lp(self):
        manifest = config(False)
        manifest['statistics_layout'] = {'dword_offset': 0x128, 'dword_player_stride': 0x44,
                                         'initial_lp_index': 8}
        _lua, trainer, _state = self.setup_runtime(manifest, before='M.put(0x200148,8000,4); M.put(0x20018c,6000,4)')
        self.assertTrue(trainer.connect())
        ok, snapshot = trainer.diagnose()
        self.assertTrue(ok)
        self.assertEqual((snapshot.initial_lp_hint[1], snapshot.initial_lp_hint[2]), (8000, 6000))
        self.assertEqual((snapshot.lp[1], snapshot.lp[2]), (4000, 4000))

    def test_close_restores_speed_only_for_same_process(self):
        _lua, trainer, state = self.setup_runtime()
        self.assertTrue(trainer.connect())
        self.assertTrue(trainer.set_speed(True))
        self.assertTrue(trainer.close())
        self.assertEqual(list(state.speed_calls.values()), [4, 1])

    def test_context_state_rejects_menu_ended_and_unknown_phases(self):
        for before in ('M.put(0x400100,0,4)', 'M.put(0x400104,8,4)',
                       'M.put(0x3004c0,1,4)', 'M.put(0x3004c4,1,4)'):
            _lua, trainer, state = self.setup_runtime(before=before)
            self.assertTrue(trainer.connect())
            self.assertFalse(trainer.apply())
            self.assertEqual(state.writes, 0)
            self.assertEqual(state.resumed, state.suspended)

    def test_local_player_one_uses_player_relative_field_and_correct_lp(self):
        manifest = config()
        manifest['statistics_layout'] = {'dword_player_stride': 0x44, 'word_player_stride': 0x96}
        manifest['profile']['fields'] = [dict(manifest['profile']['fields'][0],
                                             player_relative=True, player_stride=0x44)]
        lua, trainer, state = self.setup_runtime(manifest, before='M.put(0x300004,1,4)')
        self.assertTrue(trainer.connect())
        self.assertTrue(trainer.apply())
        self.assertEqual(lua.eval('M.memory[0x200030]'), 7)
        self.assertEqual(lua.eval('M.memory[0x200074]'), 123)
        self.assertEqual(lua.eval('(M.memory[0x400000] | (M.memory[0x400001]<<8)) ~ 0x1234'), 0)
        self.assertEqual(lua.eval('(M.memory[0x400020] | (M.memory[0x400021]<<8)) ~ 0x1234'), 8000)
        manifest['profile']['fields'][0]['player_stride'] = 0x48
        lua, trainer, state = self.setup_runtime(manifest)
        self.assertTrue(trainer.connect())
        self.assertFalse(trainer.apply())
        self.assertEqual(state.writes, 0)

    def test_generated_table_loads_with_real_hash_module_without_auto_attach(self):
        table = generate(config(False))
        script = ET.fromstring(table).findtext('LuaScript')
        lua = LuaRuntime(unpack_returned_tuples=True)
        lua.execute(MOCK)
        trainer = lua.execute(script)
        self.assertFalse(trainer.connected)
        self.assertEqual(lua.globals().M.opened, 0)
        self.assertEqual(lua.globals().M.writes, 0)
        self.assertIn('尚未完成', trainer.disabled_reason)

    def test_quality_only_existing_simple_uids_and_preserves_decorations(self):
        before = '''
M.put(0x100118,0x500000,8)
for uid=2,21 do M.put(0x500000+uid*8,1,8) end
M.put(0x500000+42*8,0x42000001,8)
M.put(0x500000+44*8,0x4000000000000001,8)
M.put(0x20002a,0x20,1) -- UID21 已出现在第一位图，优先保留其计数。
M.put(0x2000ad,4,1) -- UID42 的已有记录不可抹掉。
'''
        lua, trainer, state = self.setup_runtime(self.quality_manifest(), before=before)
        self.assertTrue(trainer.connect())
        self.assertTrue(trainer.apply())
        self.assertEqual(trainer.quality_count, 15)
        self.assertEqual(lua.eval('M.memory[0x500000+21*8]'), 3)
        self.assertEqual(lua.eval('M.memory[0x500000+20*8]'), 1)
        self.assertEqual(lua.eval('M.memory[0x500000+42*8+3]'), 0x42)
        self.assertEqual(lua.eval('M.memory[0x500000+44*8+7]'), 0x40)
        self.assertEqual(lua.eval('M.memory[0x2000ad] & 4'), 4)
        self.assertEqual(lua.eval('M.memory[0x2000a8] & 3'), 0)  # 空槽0/1不添加记录。
        self.assertEqual(state.suspended, state.resumed)

    def test_quality_insufficient_uids_rejects_entire_transaction(self):
        _lua, trainer, state = self.setup_runtime(self.quality_manifest(),
            before='M.put(0x100118,0x500000,8); M.put(0x500010,1,8)')
        self.assertTrue(trainer.connect())
        self.assertFalse(trainer.apply())
        self.assertEqual(state.writes, 0)
        self.assertEqual(state.suspended, state.resumed)

    def test_quality_partial_table_write_rolls_back_before_resume(self):
        lua, trainer, state = self.setup_runtime(self.quality_manifest(), before='''
M.put(0x100118,0x500000,8)
for uid=2,21 do M.put(0x500000+uid*8,1,8) end
M.fail_write=2
''')
        self.assertTrue(trainer.connect())
        self.assertFalse(trainer.apply())
        self.assertEqual(lua.eval('M.memory[0x500010]'), 1)
        self.assertEqual(lua.eval('M.memory[0x2000a8] or 0'), 0)
        self.assertEqual(state.suspended, state.resumed)
        self.assertIsNone(trainer.pending)

    def test_quality_local_player_one_uses_its_own_bitmap(self):
        lua, trainer, _state = self.setup_runtime(self.quality_manifest(1), before='''
M.put(0x100118,0x500000,8); M.put(0x500010,1,8); M.put(0x300004,1,4)
''')
        self.assertTrue(trainer.connect())
        self.assertTrue(trainer.apply())
        self.assertEqual(lua.eval('M.memory[0x2000a8] or 0'), 0)
        self.assertEqual(lua.eval('M.memory[0x2000e8] & 4'), 4)

    def test_quality_invalid_stride_and_value_rejected(self):
        for invalid in ('stride', 'value'):
            manifest = self.quality_manifest()
            if invalid == 'stride':
                manifest['statistics_layout']['bitmaps_player_stride'] = 32
            else:
                manifest['profile']['quality']['value'] = 4
            _lua, trainer, state = self.setup_runtime(manifest)
            self.assertTrue(trainer.connect())
            self.assertFalse(trainer.apply())
            self.assertEqual(state.writes, 0)

    def opening_manifest(self):
        manifest = config()
        manifest['statistics_layout'] = {'dword_offset': 0x128, 'dword_player_stride': 0x44,
                                         'initial_lp_index': 8}
        return manifest

    def test_auto_handles_initialized_first_turn_without_button(self):
        lua, trainer, state = self.setup_runtime(self.opening_manifest(), before='''
M.put(0x400100,0,4); M.put(0x400104,2,4)
M.put(0x200148,4000,4); M.put(0x20018c,4000,4)
''')
        self.assertTrue(trainer.connect())
        self.assertEqual(trainer.auto_tick(), (True, True))
        self.assertEqual(lua.eval('(M.memory[0x400020] | (M.memory[0x400021]<<8)) ~ 0x1234'), 0)
        writes = state.writes
        self.assertEqual(trainer.auto_tick(), (False, False))
        self.assertEqual(state.writes, writes)
        self.assertEqual(state.suspended, state.resumed)

    def test_bundled_profile_handles_new_dll_in_simulated_duel(self):
        manifest = load_manifest()
        module_base = 0x100000
        mask = 0x1234
        lp_model = manifest['lp_model']
        lp_stride = lp_model['player_stride']
        root, mask_base, lp_base, quality_base = 0x200000, 0x300000, 0x400000, 0x500000
        memory = {
            module_base + manifest['root_pointer']['rva']: (root, 8),
            module_base + lp_model['mask_pointer_rva']: (mask_base, 8),
            module_base + lp_model['lp_pointer_rva']: (lp_base, 8),
            module_base + manifest['rare_model']['pointer_rva']: (quality_base, 8),
            lp_base: (4000 ^ mask, 4),
            lp_base + lp_stride: (4000 ^ mask, 4),
        }
        for name, base, value in (('turn_number', lp_base, 0), ('phase', lp_base, 2)):
            memory[base + manifest['context_model'][name]['offset']] = (value, 4)
        layout = manifest['statistics_layout']
        lp_hint = root + layout['dword_offset'] + layout['initial_lp_index'] * 4
        memory[lp_hint] = memory[lp_hint + layout['dword_player_stride']] = (4000, 4)
        setup = [f'M.put({address},{data},{width})' for address, (data, width) in memory.items()]
        for spec in manifest['functions'].values():
            for rva, signature in (('entry_rva', 'entry_signature_hex'),
                                   ('signature_rva', 'signature_hex')):
                start = module_base + spec[rva]
                setup.extend(f'M.put({start + index},{byte},1)'
                             for index, byte in enumerate(bytes.fromhex(spec[signature])))
        setup += [
            'function enumMemoryRegions() return {{BaseAddress=0x10000,RegionSize=0x2000000,State=0x1000,Protect=4}} end',
            'function hashTrainerFile() return "' + manifest['dll']['sha256'] + '" end',
            f'for uid=2,21 do M.put({quality_base}+uid*8,1,8) end',
        ]
        lua, trainer, state = self.setup_runtime(manifest, before='\n'.join(setup))
        self.assertTrue(trainer.connect())
        self.assertEqual(trainer.auto_tick(), (True, True))
        self.assertEqual(trainer.quality_count, 15)
        ok, snapshot = trainer.diagnose()
        self.assertTrue(ok)
        self.assertEqual(snapshot.lp[2], 0)
        damage_address = root + manifest['profile']['fields'][0]['offset']
        damage = int.from_bytes(bytes(state.memory[damage_address + i] for i in range(4)), 'little')
        self.assertEqual(damage, 20000)
        writes = state.writes
        self.assertEqual(trainer.auto_tick(), (False, False))
        self.assertEqual(state.writes, writes)
        self.assertEqual(state.suspended, state.resumed)

    def test_auto_waits_for_initialized_lp_and_never_pauses_menu(self):
        for before in ('M.put(0x400100,0,4)',
                       'M.put(0x400100,0,4); M.put(0x400104,2,4); M.put(0x200148,9,4)',
                       'M.put(0x3004c0,1,4)'):
            _lua, trainer, state = self.setup_runtime(self.opening_manifest(), before=before)
            self.assertTrue(trainer.connect())
            self.assertEqual(trainer.auto_tick(), (False, False))
            self.assertEqual(state.writes, 0)
            self.assertEqual(state.suspended, 0)

    def test_auto_same_match_attempted_once_even_when_transaction_fails(self):
        lua, trainer, state = self.setup_runtime(before='M.fail_write=2')
        self.assertTrue(trainer.connect())
        self.assertEqual(trainer.auto_tick(), (True, False))
        lua.execute('M.fail_write=nil')
        writes, pauses = state.writes, state.suspended
        self.assertEqual(trainer.auto_tick(), (False, False))
        self.assertEqual((state.writes, state.suspended), (writes, pauses))

    def test_auto_new_duel_after_end_allows_reused_heap_addresses(self):
        lua, trainer, state = self.setup_runtime()
        self.assertTrue(trainer.connect())
        self.assertEqual(trainer.auto_tick(), (True, True))
        lua.execute('M.put(0x3004c0,1,4)')
        self.assertEqual(trainer.auto_tick(), (False, False))
        lua.execute('M.put(0x3004c0,0,4); M.put(0x400000,4000 ~ 0x1234,4); M.put(0x400020,4000 ~ 0x1234,4)')
        self.assertEqual(trainer.auto_tick(), (True, True))
        self.assertEqual(state.resumed, state.suspended)

    def test_auto_prewrite_failure_retries_are_bounded(self):
        lua, trainer, state = self.setup_runtime(before='M.fail_open=10')
        self.assertTrue(trainer.connect())
        for attempt in range(10):
            lua.execute(f'M.ticks={attempt * 1000}')
            self.assertEqual(trainer.auto_tick(), (True, False))
            self.assertEqual(trainer.auto_tick(), (False, False))
        lua.execute('M.ticks=10000')
        self.assertEqual(trainer.auto_tick(), (False, False))
        self.assertEqual(state.writes, 0)

    def test_auto_transient_prewrite_failure_can_recover(self):
        lua, trainer, state = self.setup_runtime(before='M.fail_open=10')
        self.assertTrue(trainer.connect())
        self.assertEqual(trainer.auto_tick(), (True, False))
        lua.execute('M.fail_open=nil; M.ticks=1000')
        self.assertEqual(trainer.auto_tick(), (True, True))
        self.assertEqual(state.suspended, state.resumed)

    def test_waiting_pointer_recovers_without_writes_or_pauses(self):
        lua, trainer, state = self.setup_runtime(before='M.put(0x100100,0,8)')
        self.assertTrue(trainer.connect())
        self.assertEqual(trainer.auto_tick(), (False, False))
        self.assertEqual(trainer.wait_state, 'waiting_pointer')
        self.assertEqual((state.writes, state.suspended), (0, 0))
        lua.execute('M.put(0x100100,0x200000,8)')
        self.assertEqual(trainer.auto_tick(), (True, True))

    def test_native_unicode_hash_bridge_takes_priority(self):
        _lua, trainer, state = self.setup_runtime(before="""
M.bad_hash=true
function hashTrainerFile(path) return string.rep('a',64),nil end
""")
        self.assertTrue(trainer.connect())
        self.assertEqual(state.writes, 0)

    def test_connection_failure_categories(self):
        for before, code in [
            ('M.pid=0', 'waiting_process'),
            ('function enumModules() return {} end', 'waiting_module'),
            ('M.bad_hash=true', 'unsupported_version'),
            ('M.memory[0x100010]=0xcc', 'signature_mismatch'),
            ('function hashTrainerFile() return nil,"读取失败" end', 'file_read_failed'),
        ]:
            with self.subTest(code=code):
                _lua, trainer, state = self.setup_runtime(before=before)
                self.assertFalse(trainer.connect())
                self.assertEqual(trainer.connection_code, code)
                self.assertEqual((state.writes, state.suspended), (0, 0))


if __name__ == '__main__':
    unittest.main()
