"""构建原生Windows单文件交付；保留已有EXE和构建报告。"""

import argparse
import hashlib
import json
from importlib.metadata import version
from pathlib import Path
import subprocess
import sys

from .build import workspace_path
from .windows_gui import RELEASE_VERSION


def build(output_directory):
    package = Path(__file__).resolve().parent
    output = workspace_path(output_directory)
    target = output / 'DuelScoreTrainer.exe'
    report = output / '构建记录.json'
    if target.exists() or report.exists():
        raise FileExistsError('交付物已存在，请使用新的输出目录')
    assets = ['manifest.json', 'sha256.lua', 'trainer.lua', 'profiles/路人九千分.json']
    command = [sys.executable, '-m', 'PyInstaller', '--noconfirm', '--onefile', '--windowed',
               '--uac-admin', '--name', 'DuelScoreTrainer', '--distpath', str(output),
               '--workpath', str(package / 'build/native'), '--specpath', str(package / 'build'),
               '--hidden-import', 'lupa.lua53', '--collect-binaries', 'lupa']
    for asset in assets:
        destination = 'duel_score_trainer/' + str(Path(asset).parent).replace('\\', '/')
        command += ['--add-data', str(package / asset) + ';' + destination]
    command += [str(package / 'windows_gui.py')]
    subprocess.run(command, check=True)
    sources = assets + ['windows_gui.py', 'live_validate.py', 'make_table.py', 'inspect_runtime.py',
                        'build_native.py', 'requirements.txt', 'requirements-build.txt']
    report.write_text(json.dumps({
        '说明': '构建与源文件指纹；实际验收以真实游戏记录为准',
        '版本': RELEASE_VERSION,
        'Python版本': sys.version,
        '构建依赖': {name: version(name) for name in ('pyinstaller', 'lupa')},
        '输出SHA256': hashlib.sha256(target.read_bytes()).hexdigest(),
        '源文件SHA256': {name: hashlib.sha256((package / name).read_bytes()).hexdigest()
                      for name in sources},
    }, ensure_ascii=False, indent=2), encoding='utf-8')
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args()
    print('已完成原生程序构建：' + str(build(args.output_dir)))


if __name__ == '__main__':
    main()
