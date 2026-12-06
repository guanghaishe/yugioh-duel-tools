"""原生中文界面：所有Lua和进程操作均由同一个工作线程串行执行。"""

import json
from pathlib import Path
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk

from duel_score_trainer.live_validate import create_controller

RELEASE_VERSION = '2026.12.02'


def resource_root():
    if getattr(sys, 'frozen', False):
        return Path(sys._MEIPASS) / 'duel_score_trainer'
    return Path(__file__).resolve().parent


def load_manifest():
    root = resource_root()
    manifest = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))
    profile = json.loads((root / 'profiles/路人九千分.json').read_text(encoding='utf-8'))
    if manifest['dll']['sha256'] != profile['dll_sha256']:
        raise ValueError('配置与DLL指纹不一致')
    manifest['profile'] = profile
    return manifest


class ControllerWorker:
    """退出请求也排队处理；未归还线程计数时保留控制器和进程句柄。"""

    RETRY_STOP_CODES = frozenset({'unsupported_version', 'signature_mismatch', 'invalid_config'})

    def __init__(self, manifest, log_directory, *, retry_interval=1.0, poll_interval=0.25):
        self.manifest, self.log_directory = manifest, log_directory
        self.commands, self.events = queue.Queue(), queue.Queue()
        self.auto_enabled = True
        self.connection_requested = True
        self.retry_interval, self.poll_interval = retry_interval, poll_interval
        self.retry_stopped = False
        self.next_connect = 0.0
        self._last_event = None
        self.thread = threading.Thread(target=self.run, name='决斗控制器', daemon=False)
        self.thread.start()

    def run(self):
        bridge, trainer = None, None

        def blocked():
            return bool(trainer is not None and
                        (trainer.pending or getattr(trainer, 'rollback_failed', False)))

        def emit(success=False, *, force=False, command=None, error=None):
            event = {'success': bool(success), 'connected': bool(trainer is not None and trainer.connected),
                     'pending': blocked(), 'retry_stopped': self.retry_stopped,
                     'connection_code': getattr(trainer, 'connection_code', None) if trainer is not None else None,
                     'wait_state': getattr(trainer, 'wait_state', None) if trainer is not None else None,
                     'wait_message': getattr(trainer, 'wait_message', None) if trainer is not None else None,
                     'logs': list(trainer.logs.values()) if trainer is not None else []}
            if error:
                event['error'] = error
            key = repr(event)
            if force or key != self._last_event:
                self._last_event = key
                if command:
                    event['command'] = command
                self.events.put(event)

        def release_bridge():
            if bridge is not None and bridge.handle:
                bridge.close_process()

        def update_retry_state():
            self.retry_stopped = trainer.connection_code in self.RETRY_STOP_CODES

        def connect():
            nonlocal bridge, trainer
            if blocked():
                raise RuntimeError('必须先处理未恢复线程或回滚失败，不能重新连接')
            if trainer is None:
                bridge, trainer = create_controller(self.manifest, self.log_directory, True, resource_root())
            self.retry_stopped = False
            try:
                success = trainer.connect()
            except Exception:
                if not blocked():
                    trainer.connected = False
                    trainer.connection_code = 'connection_error'
                    release_bridge()
                raise
            update_retry_state()
            self.next_connect = time.monotonic() + self.retry_interval
            # 签名不符时，保留句柄以判断这个进程何时退出。
            if not success and not blocked() and trainer.connection_code != 'signature_mismatch':
                release_bridge()
            return success

        while True:
            try:
                command = self.commands.get(timeout=self.poll_interval)
            except queue.Empty:
                command = 'tick'
            try:
                if command == 'tick':
                    if trainer is not None and not blocked():
                        if trainer.connection_code == 'signature_mismatch':
                            exited = bridge.has_exited(trainer.pid)
                        else:
                            exited = trainer.connected and not self.retry_stopped and not bridge.is_alive(trainer.pid)
                        if exited:
                            release_bridge()
                            trainer.connected = False
                            trainer.connection_code = 'waiting_process'
                            trainer.wait_state = 'waiting_process'
                            trainer.wait_message = '原游戏进程已经退出，等待游戏重新启动'
                            self.retry_stopped = False
                            self.next_connect = 0
                    if self.connection_requested and not self.retry_stopped and not blocked():
                        if (trainer is None or not trainer.connected) and time.monotonic() >= self.next_connect:
                            # 连接意图与自动处理开关分离，关闭自动归零也可正常等待游戏启动。
                            try:
                                success = connect()
                            except Exception:
                                self.next_connect = time.monotonic() + self.retry_interval
                                raise
                            emit(success)
                    if (trainer is not None and trainer.connected and self.auto_enabled
                            and not self.retry_stopped and not blocked()):
                        attempted, success = trainer.auto_tick()
                        update_retry_state()
                        emit(success if attempted else False)
                    continue
                elif isinstance(command, tuple) and command[0] == 'auto':
                    self.auto_enabled = command[1]
                    if self.retry_stopped:
                        emit(force=True)
                    else:
                        self.events.put({'auto_enabled': self.auto_enabled})
                    continue
                elif command == 'connect':
                    self.connection_requested = True
                    success = connect()
                elif command == 'close':
                    if trainer is not None and not trainer.close():
                        raise RuntimeError('仍有未恢复的线程记录，工具必须保持打开')
                    if blocked():
                        raise RuntimeError('存在未恢复线程或回滚失败，工具必须保持打开')
                    release_bridge()
                    self.events.put({'closed': True})
                    return
                else:
                    if trainer is None:
                        raise RuntimeError('请先连接游戏')
                    if command not in ('diagnose', 'apply', 'retry_resume'):
                        raise ValueError('未知操作')
                    result = getattr(trainer, command)()
                    success = result[0] if isinstance(result, tuple) else result
                    update_retry_state()
                emit(success, force=True, command=command)
            except Exception as error:
                emit(force=command != 'tick', command=command if command != 'tick' else None, error=str(error))


class Window:
    def __init__(self, root, worker):
        self.root, self.worker, self.busy = root, worker, False
        root.title(f'决斗评分工具 · 路人9000分 · {RELEASE_VERSION}')
        root.geometry('820x520')
        root.minsize(740, 460)
        panel = ttk.Frame(root, padding=16)
        panel.pack(fill='both', expand=True)
        ttk.Label(panel, text='普通路人历史实测9000分，实际分数以游戏结算为准',
                  font=('Microsoft YaHei UI', 13)).pack(anchor='w')
        ttk.Label(panel, text='连接后选择游戏中的“自动决斗”；工具会等待初始化完成，自动把对手LP归零并补齐评分。',
                  wraplength=760).pack(anchor='w', pady=(8, 12))
        self.auto = tk.BooleanVar(value=True)
        ttk.Checkbutton(panel, text='自动处理新决斗（每场一次）', variable=self.auto,
                        command=lambda: self.worker.commands.put(('auto', self.auto.get()))).pack(anchor='w', pady=(0, 10))
        buttons = ttk.Frame(panel)
        buttons.pack(fill='x')
        self.buttons = []
        for caption, action in [('连接／重新连接', 'connect'), ('只读诊断', 'diagnose'),
                                ('本场执行一次', 'apply'), ('重试恢复线程', 'retry_resume')]:
            button = ttk.Button(buttons, text=caption, command=lambda value=action: self.submit(value))
            button.pack(side='left', padx=(0, 8))
            self.buttons.append(button)
        self.status = tk.StringVar(value='正在等待游戏启动并自动连接；首次核对完整指纹请稍候。')
        ttk.Label(panel, textvariable=self.status, wraplength=760).pack(anchor='w', pady=10)
        self.log = tk.Text(panel, wrap='word', state='disabled', font=('Microsoft YaHei UI', 10))
        self.log.pack(fill='both', expand=True)
        ttk.Label(panel, text='无需逐场点击执行；只需正常进入自动决斗。关闭不会撤销已经结算的结果。',
                  wraplength=760).pack(anchor='w', pady=(8, 0))
        root.protocol('WM_DELETE_WINDOW', lambda: self.submit('close'))
        root.after(100, self.poll)

    def submit(self, action):
        if self.busy and action != 'close':
            return
        self.busy = True
        for button in self.buttons:
            button.configure(state='disabled')
        self.status.set('正在核对版本／执行操作，请稍候并保留此窗口……')
        self.worker.commands.put(action)

    def poll(self):
        try:
            event = self.worker.events.get_nowait()
        except queue.Empty:
            pass
        else:
            if event.get('closed'):
                self.root.destroy()
                return
            if 'auto_enabled' in event:
                self.status.set('自动处理已开启，等待新决斗。' if event['auto_enabled'] else '自动处理已关闭。')
                self.root.after(100, self.poll)
                return
            if event.get('command'):
                self.busy = False
                for button in self.buttons:
                    button.configure(state='normal')
            if 'logs' in event:
                self.log.configure(state='normal')
                self.log.delete('1.0', 'end')
                self.log.insert('end', '\n'.join(event['logs']))
                self.log.see('end')
                self.log.configure(state='disabled')
            status = event.get('error')
            if not status and event.get('pending'):
                status = '存在未恢复线程或回滚失败，请保持窗口打开并处理恢复。'
            if not status and event.get('connection_code') == 'signature_mismatch':
                status = '原始指令不符。请关闭其他修改器。游戏重启后会自动重新核对，也可手动重新连接。详情见日志。'
            if not status and event.get('retry_stopped'):
                status = '版本或配置不兼容，已停止自动重试。请查看日志，修正后可手动重新连接。'
            if not status and event.get('wait_message'):
                prefix = '已连接游戏；' if event.get('connected') else '正在等待连接；'
                status = prefix + event['wait_message']
            if not status:
                messages = {'waiting_process': '等待游戏启动，将自动重试连接。',
                            'waiting_module': '已找到游戏，等待 duel.dll 加载后自动重试。',
                            'open_failed': '暂时无法打开游戏，将自动重试。',
                            'file_read_failed': '暂时无法核对 DLL 文件，将自动重试。',
                            'connection_error': '连接暂时不可用，将自动重试。'}
                status = messages.get(event.get('connection_code'))
            if not status:
                status = ('已连接游戏，等待新决斗初始化。' if event.get('connected')
                          else '等待游戏启动，将自动重试连接。')
            self.status.set(status)
        self.root.after(100, self.poll)


def main():
    log_directory = Path(sys.executable).parent if getattr(sys, 'frozen', False) else resource_root()
    manifest = load_manifest()
    root = tk.Tk()
    Window(root, ControllerWorker(manifest, log_directory))
    root.mainloop()


if __name__ == '__main__':
    main()
