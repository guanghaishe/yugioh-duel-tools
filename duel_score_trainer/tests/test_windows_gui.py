"""使用替身验证串行控制器重连，不访问真实游戏。"""

import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from duel_score_trainer.live_validate import Bridge
from duel_score_trainer.windows_gui import ControllerWorker


class FakeTrainer:
    def __init__(self, outcomes, bridge, runtime_mismatch):
        self.outcomes = iter(outcomes)
        self.bridge = bridge
        self.runtime_mismatch = runtime_mismatch
        self.connected = False
        self.pending = None
        self.rollback_failed = False
        self.logs = {}
        self.calls = 0
        self.auto_calls = 0
        self.connection_code = None

    def connect(self):
        self.calls += 1
        self.connection_code = next(self.outcomes)
        if self.connection_code != 'waiting_process' and not self.bridge.handle:
            self.bridge.handle = self.calls
        self.connected = self.connection_code == 'ready'
        return self.connected

    def check_runtime(self, action):
        if self.runtime_mismatch == action:
            self.runtime_mismatch = None
            self.connection_code = 'signature_mismatch'
            self.connected = False

    def auto_tick(self):
        self.auto_calls += 1
        self.check_runtime('auto_tick')
        return False, False

    def diagnose(self):
        self.check_runtime('diagnose')
        return False, None

    def apply(self):
        self.check_runtime('apply')
        return False

    def close(self):
        return not (self.pending or self.rollback_failed)


class FakeBridge:
    def __init__(self, alive):
        self.handle = None
        self.alive = iter(alive)
        self.liveness_checks = []
        self.released_handles = []

    def close_process(self):
        self.released_handles.append(self.handle)
        self.handle = None

    def _liveness(self, pid):
        self.liveness_checks.append((pid, self.handle))
        return next(self.alive, True) if self.handle is not None else None

    def is_alive(self, pid):
        return self._liveness(pid) is True

    def has_exited(self, pid):
        return self._liveness(pid) is False


class WorkerTests(unittest.TestCase):
    def run_commands(self, outcomes, commands, *, alive=(), runtime_mismatch=None):
        bridge = FakeBridge(alive)
        trainer = FakeTrainer(outcomes, bridge, runtime_mismatch)
        trainer.pid = 123
        with patch('duel_score_trainer.windows_gui.threading.Thread.start'), patch(
                'duel_score_trainer.windows_gui.create_controller', return_value=(bridge, trainer)):
            worker = ControllerWorker({}, Path('.'), retry_interval=0)
            for command in commands:
                worker.commands.put(command)
            worker.run()
        return worker, trainer

    def test_delayed_process_and_module_retry_then_connect(self):
        worker, trainer = self.run_commands(
            ['waiting_process', 'waiting_module', 'ready'], ['tick', 'tick', 'tick', 'close'])
        self.assertEqual(trainer.calls, 3)
        self.assertEqual(trainer.auto_calls, 1)
        self.assertFalse(worker.retry_stopped)

    def test_auto_off_still_connects_without_applying(self):
        _worker, trainer = self.run_commands(['ready'], [('auto', False), 'tick', 'close'])
        self.assertEqual((trainer.calls, trainer.auto_calls), (1, 0))

    def test_incompatible_stops_until_manual_reconnect(self):
        for code in ('unsupported_version', 'invalid_config'):
            with self.subTest(code=code):
                worker, trainer = self.run_commands([code], ['tick', 'tick', 'close'])
                self.assertEqual(trainer.calls, 1)
                self.assertTrue(worker.retry_stopped)
                self.assertEqual(trainer.bridge.liveness_checks, [])
                self.assertEqual(trainer.bridge.released_handles, [1])
        worker, trainer = self.run_commands(
            ['unsupported_version', 'ready'], ['tick', 'tick', 'connect', 'close'])
        self.assertEqual(trainer.calls, 2)
        self.assertFalse(worker.retry_stopped)

    def test_game_restart_reconnects(self):
        # 已连接句柄报告退出后，下一次轮询重新连接。
        _worker, trainer = self.run_commands(['ready', 'ready'], ['tick', 'tick', 'close'], alive=[False])
        self.assertEqual(trainer.calls, 2)

    def test_initial_signature_mismatch_waits_for_bound_handle_exit(self):
        for auto_enabled in (True, False):
            with self.subTest(auto_enabled=auto_enabled):
                worker, trainer = self.run_commands(
                    ['signature_mismatch', 'ready'],
                    [('auto', auto_enabled), 'tick', 'tick', 'tick', 'tick', 'close'],
                    alive=[True, True, False])
                self.assertEqual(trainer.calls, 2)
                self.assertEqual(trainer.auto_calls, int(auto_enabled))
                self.assertEqual(trainer.bridge.liveness_checks, [(123, 1)] * 3)
                self.assertEqual(trainer.bridge.released_handles, [1, 2])
                self.assertFalse(worker.retry_stopped)

    def test_unknown_liveness_keeps_signature_mismatch_blocked(self):
        worker, trainer = self.run_commands(
            ['signature_mismatch'], ['tick', 'tick', 'tick', 'close'], alive=[None, True])
        self.assertEqual((trainer.calls, trainer.auto_calls), (1, 0))
        self.assertTrue(worker.retry_stopped)
        self.assertEqual(trainer.bridge.liveness_checks, [(123, 1)] * 2)
        self.assertEqual(trainer.bridge.released_handles, [1])

    def test_manual_reconnect_rechecks_live_process_and_still_enforces_signature(self):
        worker, trainer = self.run_commands(
            ['signature_mismatch', 'signature_mismatch', 'ready'],
            ['tick', 'tick', 'connect', 'tick', 'connect', 'close'])
        self.assertEqual(trainer.calls, 3)
        self.assertEqual(trainer.bridge.liveness_checks, [(123, 1)] * 2)
        self.assertEqual(trainer.bridge.released_handles, [1])
        attempted = [event for event in worker.events.queue if event.get('command') == 'connect']
        self.assertEqual([(event['success'], event['retry_stopped']) for event in attempted],
                         [(False, True), (True, False)])

    def test_runtime_signature_mismatch_waits_for_exit_after_automatic_or_manual_checks(self):
        for action in ('auto_tick', 'diagnose', 'apply'):
            with self.subTest(action=action):
                commands = ['tick'] if action == 'auto_tick' else [('auto', False), 'tick', action]
                worker, trainer = self.run_commands(
                    ['ready', 'ready'], commands + ['tick', 'tick', 'close'],
                    alive=[True, False], runtime_mismatch=action)
                self.assertEqual(trainer.calls, 2)
                self.assertEqual(trainer.auto_calls, 2 if action == 'auto_tick' else 0)
                self.assertEqual(trainer.bridge.liveness_checks, [(123, 1)] * 2)
                self.assertEqual(trainer.bridge.released_handles, [1, 2])
                mismatch = next(event for event in worker.events.queue
                                if event.get('connection_code') == 'signature_mismatch')
                self.assertTrue(mismatch['retry_stopped'])
                self.assertFalse(mismatch['connected'])

    def test_unicode_dll_hash_and_missing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            dll = Path(directory) / '朋友的游戏目录' / 'duel.dll'
            dll.parent.mkdir()
            dll.write_bytes(b'test DLL')
            self.assertEqual(Bridge.hash_file(str(dll)), (hashlib.sha256(b'test DLL').hexdigest(), None))
            dll.unlink()
            digest, error = Bridge.hash_file(str(dll))
            self.assertIsNone(digest)
            self.assertIn('系统错误码', error)
