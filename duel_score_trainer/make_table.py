"""将已校验版本清单与可读 Lua 源码组合成可编辑的 CE 表。"""

import argparse
import json
import xml.etree.ElementTree as ET
from pathlib import Path


def lua_value(value):
    if value is None:
        return "nil"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str):
        # Lua 字符串不用 JSON 的 \u 转义；控制字符逐字节转义。
        return '"' + ''.join('\\' + x if x in '\\"' else
                             f'\\{ord(x):03d}' if ord(x) < 32 else x for x in value) + '"'
    if isinstance(value, list):
        return '{' + ','.join(lua_value(x) for x in value) + '}'
    if isinstance(value, dict):
        return '{' + ','.join('[' + lua_value(str(k)) + ']=' + lua_value(v)
                              for k, v in value.items()) + '}'
    raise TypeError(f"无法转换为 Lua：{type(value).__name__}")


def generate(manifest: dict) -> bytes:
    root = Path(__file__).parent
    if manifest.get('schema_version') != 1 or len(manifest.get('dll', {}).get('sha256', '')) != 64:
        raise ValueError('版本清单格式不正确')
    script = ('local CONFIG = ' + lua_value(manifest) + '\n'
              + 'local HASH = (function()\n' + (root/'sha256.lua').read_text(encoding='utf-8')
              + '\nend)()\n' + (root/'trainer.lua').read_text(encoding='utf-8'))
    table = ET.Element('CheatTable', {'CheatEngineTableVersion': '45'})
    ET.SubElement(table, 'CheatEntries')
    ET.SubElement(table, 'UserdefinedSymbols')
    ET.SubElement(table, 'LuaScript').text = script
    return ET.tostring(table, encoding='utf-8', xml_declaration=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--profile', type=Path, help='可选的已核对字段配置；省略时保持只读')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding='utf-8'))
    if args.profile:
        profile = json.loads(args.profile.read_text(encoding='utf-8'))
        if profile.get('dll_sha256') != manifest['dll']['sha256']:
            raise ValueError('字段配置与版本清单的 DLL 哈希不匹配')
        manifest['profile'] = profile
    data = generate(manifest)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(data)
    print(f'已生成中文修改器脚本：{args.output}')


if __name__ == '__main__':
    main()
