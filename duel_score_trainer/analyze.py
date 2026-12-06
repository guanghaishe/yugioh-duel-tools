"""从已登记版本的导出函数及指令语义生成静态地址证据。"""

import argparse
import hashlib
import json
from pathlib import Path

from capstone import CS_ARCH_X86, CS_GRP_JUMP, CS_GRP_RET, CS_MODE_64, Cs
from capstone.x86 import X86_OP_IMM, X86_OP_MEM, X86_OP_REG, X86_REG_RIP

from .pe import PE, PEError

SUPPORTED_DLL_SHA256 = frozenset({
    'c42d35d34ceb543b159c9b8c3d4e9a55243a5898d75a09efc0bf7d73b3cb5b26',
    '66193d0d12f5fb5ef2fb9f5df1dfd6defae1432c9336ce6880e44190f7eb1ca7',
})
ROOT_EXPORTS = ('DLL_SetWorkMemory', 'DLL_DuelResultGetData', 'DLL_DuelResultGetMemo')
FUNCTION_EXPORTS = ('DLL_DuelGetLP', 'DLL_CardRareGetRareByUniqueID',
                    'DLL_DuelWhichTurnNow', 'DLL_DuelGetDuelResult',
                    'DLL_CardRareSetRare', 'DLL_CardRareSetBuffer',
                    'DLL_DuelGetTurnNum', 'DLL_DuelGetCurrentPhase',
                    'DLL_DuelGetDuelFinish', 'DLL_DuelIsMyself', 'DLL_CardRareGetBufferSize')


def instructions(pe, start, span=4096):
    """沿函数内控制流解码；不跟随调用，不把返回后的填充当指令。"""
    engine = Cs(CS_ARCH_X86, CS_MODE_64)
    engine.detail = True
    pending, decoded, covered = [start], {}, {}
    while pending:
        position = pending.pop()
        while position not in decoded:
            if not start <= position < start + span:
                raise PEError('函数控制流超出允许范围')
            if position in covered:
                raise PEError('分支落入指令中间')
            section = pe.section_at(position)
            available = min(15, section.rva + section.raw_size - position)
            if available <= 0 or not section.flags & 0x20000000:
                raise PEError('函数控制流进入无效代码区域')
            instruction = next(engine.disasm(pe.read_rva(position, available), position, 1), None)
            if instruction is None:
                raise PEError('无法完整反汇编指令')
            for byte in range(position, position + instruction.size):
                if byte in covered:
                    raise PEError('指令范围发生重叠')
                covered[byte] = position
            decoded[position] = instruction
            if instruction.group(CS_GRP_RET):
                break
            if instruction.group(CS_GRP_JUMP):
                operand = instruction.operands[0]
                if operand.type != X86_OP_IMM:
                    raise PEError('函数含未支持的间接分支')
                pending.append(operand.imm)
                if instruction.mnemonic == 'jmp':
                    break
            position += instruction.size
            if len(decoded) > 2048:
                raise PEError('函数指令数量超过限制')
    return [decoded[address] for address in sorted(decoded)]


def instruction_record(instruction):
    return {'rva': instruction.address, 'bytes': instruction.bytes.hex(' ').upper(),
            'mnemonic': instruction.mnemonic, 'operands': instruction.op_str}


def root_references(pe, name, entry, body, decoded):
    result = []
    for ins in decoded:
        if ins.mnemonic != 'mov' or len(ins.operands) != 2:
            continue
        target_operand = 0 if name == ROOT_EXPORTS[0] else 1
        mem, reg = ins.operands[target_operand], ins.operands[1 - target_operand]
        if (mem.type != X86_OP_MEM or mem.size != 8 or mem.mem.base != X86_REG_RIP
                or reg.type != X86_OP_REG or reg.size != 8):
            continue
        target = ins.address + ins.size + mem.mem.disp
        try:
            section = pe.section_at(target, 8)
        except PEError:
            continue
        if not section.flags & 0x80000000 or section.flags & 0x20000000:
            continue
        result.append({'export': name, 'entry_rva': entry, 'body_rva': body,
                       'instruction_rva': ins.address, 'instruction_size': ins.size,
                       'bytes': ins.bytes.hex(' ').upper(), 'displacement': mem.mem.disp,
                       'target_rva': target,
                       'direction': '写入' if target_operand == 0 else '读取',
                       'register': ins.reg_name(reg.reg)})
    return result


def lp_model(pe, decoded):
    """严格核对当前生命值读取数据流，所有数值均从操作数提取。"""
    if [ins.mnemonic for ins in decoded] != ['mov', 'and', 'imul', 'mov', 'movzx', 'xor', 'ret']:
        raise PEError('生命值函数指令布局不符合已分析模型')
    load_mask, player_mask, multiply, load_lp, read_mask, decode, _ = decoded

    def register(operand, name):
        return operand.type == X86_OP_REG and load_mask.reg_name(operand.reg) == name

    def rip_load(instruction, destination):
        if (len(instruction.operands) != 2
                or not register(instruction.operands[0], destination)):
            raise PEError('生命值全局加载寄存器不符')
        operand = instruction.operands[1]
        if operand.type != X86_OP_MEM or operand.size != 8 or operand.mem.base != X86_REG_RIP:
            raise PEError('生命值全局加载不是 64 位 RIP 寻址')
        target = instruction.address + instruction.size + operand.mem.disp
        section = pe.section_at(target, 8)
        if not section.flags & 0x80000000 or section.flags & 0x20000000:
            raise PEError('生命值指针未位于可写数据段')
        return target

    mask_pointer = rip_load(load_mask, 'rax')
    lp_pointer = rip_load(load_lp, 'rcx')
    if (len(player_mask.operands) != 2 or not register(player_mask.operands[0], 'ecx')
            or player_mask.operands[1].type != X86_OP_IMM
            or player_mask.operands[1].imm != 1):
        raise PEError('生命值玩家索引约束不符')
    if (len(multiply.operands) != 3 or not register(multiply.operands[0], 'rdx')
            or not register(multiply.operands[1], 'rcx')
            or multiply.operands[2].type != X86_OP_IMM
            or multiply.operands[2].imm <= 0):
        raise PEError('生命值玩家步长模型不符')
    mask_operand, lp_operand = read_mask.operands[1], decode.operands[1]
    if (not register(read_mask.operands[0], 'eax') or mask_operand.type != X86_OP_MEM
            or mask_operand.size != 2 or mask_operand.mem.base != load_mask.operands[0].reg
            or mask_operand.mem.index or mask_operand.mem.disp):
        raise PEError('生命值掩码不是无偏移 WORD 读取')
    if (not register(decode.operands[0], 'eax') or lp_operand.type != X86_OP_MEM
            or lp_operand.size != 4 or lp_operand.mem.disp or lp_operand.mem.scale != 1
            or {decode.reg_name(lp_operand.mem.base), decode.reg_name(lp_operand.mem.index)} != {'rcx', 'rdx'}):
        raise PEError('生命值数据不是 DWORD XOR 模型')
    return {'mask_pointer_rva': mask_pointer, 'lp_pointer_rva': lp_pointer,
            'player_stride': multiply.operands[2].imm,
            'player_index_mask': player_mask.operands[1].imm,
            'mask_width': mask_operand.size, 'lp_width': lp_operand.size,
            'encoding': 'xor', 'status': '静态数据流确认；真实决斗尚未验证',
            'references': [instruction_record(ins) for ins in decoded]}


def resolve_root(all_references):
    """用三个函数及摘要重复使用特征交叉确认唯一候选。"""
    if len(all_references) != 3:
        raise PEError('必须提供三个函数的引用证据')
    candidates = set.intersection(*[{ref['target_rva'] for ref in refs}
                                    for refs in all_references])
    # 摘要函数反复取同一统计根指针，而另一共同全局量仅用于尾部辅助数据。
    # 该约束针对已审计版本；函数变化后仍须重新分析，不能直接放宽哈希检查。
    memo_counts = {}
    for reference in all_references[2]:
        target = reference['target_rva']
        memo_counts[target] = memo_counts.get(target, 0) + 1
    candidates = {target for target in candidates if memo_counts.get(target, 0) >= 2}
    if len(candidates) != 1:
        raise PEError('三处引用没有唯一共同根指针候选')
    candidate = candidates.pop()
    return candidate, [reference for refs in all_references for reference in refs
                       if reference['target_rva'] == candidate]


def context_model(pe, decoded_functions):
    """提取简单只读 getter 中的全局指针及字段偏移。"""
    models = {}
    names = {'turn_number': 'DLL_DuelGetTurnNum', 'phase': 'DLL_DuelGetCurrentPhase',
             'result': 'DLL_DuelGetDuelResult', 'finish': 'DLL_DuelGetDuelFinish',
             'local_player': 'DLL_DuelIsMyself'}
    for key, name in names.items():
        code = decoded_functions[name]
        expected = ['mov', 'mov', 'xor', 'and', 'cmp', 'sete', 'ret'] if key == 'local_player' else ['mov', 'mov', 'ret']
        if [ins.mnemonic for ins in code] != expected:
            raise PEError('决斗状态 getter 布局不受支持：' + name)
        load, field = code[:2]
        if (len(load.operands) != 2 or load.operands[0].type != X86_OP_REG
                or load.reg_name(load.operands[0].reg) != 'rax'
                or load.operands[1].type != X86_OP_MEM or load.operands[1].size != 8
                or load.operands[1].mem.base != X86_REG_RIP):
            raise PEError('决斗状态 getter 全局加载不符')
        source = field.operands[1]
        if (source.type != X86_OP_MEM or source.size != 4
                or source.mem.base != load.operands[0].reg or source.mem.index
                or source.mem.disp < 0):
            raise PEError('决斗状态 getter 字段读取不符')
        pointer_rva = load.address + load.size + load.operands[1].mem.disp
        if not pe.section_at(pointer_rva, 8).flags & 0x80000000:
            raise PEError('决斗状态全局指针不在数据段')
        model = {'export': name, 'pointer_rva': pointer_rva, 'offset': source.mem.disp,
                 'width': source.size, 'status': '静态数据流确认'}
        if key == 'local_player':
            mask = code[3]
            if (field.operands[0].type != X86_OP_REG or field.reg_name(field.operands[0].reg) != 'edx'
                    or mask.operands[0].type != X86_OP_REG or mask.operands[0].reg != field.operands[0].reg
                    or mask.operands[1].type != X86_OP_IMM or mask.operands[1].imm != 1):
                raise PEError('本机玩家索引模型不符')
            model['index_mask'] = mask.operands[1].imm
        elif field.reg_name(field.operands[0].reg) != 'eax':
            raise PEError('决斗状态 getter 返回寄存器不符')
        models[key] = model
    return models


def rare_model(pe, decoded_functions):
    """仅提取品质数组读取宽度和容量，不推断品质值的实际含义。"""
    getter = decoded_functions['DLL_CardRareGetRareByUniqueID']
    size_getter = decoded_functions['DLL_CardRareGetBufferSize']
    load = getter[0]
    if (load.mnemonic != 'mov' or load.operands[0].type != X86_OP_REG
            or load.reg_name(load.operands[0].reg) != 'rdx'
            or load.operands[1].type != X86_OP_MEM or load.operands[1].mem.base != X86_REG_RIP
            or load.operands[1].size != 8):
        raise PEError('品质数组全局指针读取不符')
    accesses = [ins for ins in getter if ins.mnemonic == 'mov'
                and len(ins.operands) == 2 and ins.operands[1].type == X86_OP_MEM
                and ins.operands[1].mem.base == load.operands[0].reg
                and ins.operands[1].mem.index]
    if len(accesses) != 1:
        raise PEError('品质数组索引读取不唯一')
    operand = accesses[0].operands[1]
    if operand.size != 8 or operand.mem.scale != 8 or operand.mem.disp:
        raise PEError('品质数组元素模型不符')
    if ([ins.mnemonic for ins in size_getter] != ['mov', 'ret']
            or size_getter[0].operands[1].type != X86_OP_IMM):
        raise PEError('品质数组容量 getter 不符')
    capacity_bytes = size_getter[0].operands[1].imm
    if capacity_bytes <= 0 or capacity_bytes % operand.size:
        raise PEError('品质数组容量不是元素宽度的整数倍')
    target = load.address + load.size + load.operands[1].mem.disp
    pe.section_at(target, 8)
    return {'pointer_rva': target, 'element_width': operand.size,
            'index_scale': operand.mem.scale, 'capacity_bytes': capacity_bytes,
            'capacity': capacity_bytes // operand.size, 'status': '静态布局确认；品质修改未实测'}


def analyze_dll(path):
    data = Path(path).read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest not in SUPPORTED_DLL_SHA256:
        raise PEError('未知 DLL 哈希；需要重新分析，不能直接扩大允许列表')
    pe = PE(data)
    if pe.bits != 64 or pe.machine != 0x8664:
        raise PEError('目标 DLL 必须是 AMD64 PE32+')
    exports = pe.exports()
    all_references, functions, decoded_functions = [], {}, {}
    for name in ROOT_EXPORTS + FUNCTION_EXPORTS:
        if name not in exports:
            raise PEError('缺少必需导出：' + name)
        entry = exports[name]
        body = pe.follow_jump(entry)
        decoded = instructions(pe, body)
        decoded_functions[name] = decoded
        if name in ROOT_EXPORTS:
            references = root_references(pe, name, entry, body, decoded)
            all_references.append(references)
        end = max(ins.address + ins.size for ins in decoded)
        functions[name] = {
            'entry_rva': entry, 'body_rva': body, 'signature_rva': body,
            'entry_signature_hex': pe.read_rva(entry, min(16, pe.section_at(entry).rva
                                                         + pe.section_at(entry).raw_size-entry)).hex(' ').upper(),
            'signature_hex': pe.read_rva(body, end-body).hex(' ').upper(),
            'status': '静态定位完成；字段含义及功能未实测',
            'instructions': [instruction_record(ins) for ins in decoded],
        }
    candidate, references = resolve_root(all_references)
    return {
        'schema_version': 1,
        'dll': {'sha256': digest, 'image_base': pe.image_base,
                'image_size': pe.image_size, 'machine': pe.machine},
        'root_pointer': {'rva': candidate, 'width': 8, 'status': '静态定位完成',
                         'references': references},
        'functions': functions,
        'lp_model': lp_model(pe, decoded_functions['DLL_DuelGetLP']), 'fields': [],
        'context_model': context_model(pe, decoded_functions),
        'rare_model': rare_model(pe, decoded_functions),
        # 两个已登记版本的结算复制布局一致；具体计数含义仍由运行时证据决定。
        'statistics_layout': {'dword_offset': 0x128, 'dword_player_stride': 0x44,
                              'dword_count': 17, 'word_offset': 0x1b0,
                              'word_player_stride': 0x96, 'word_count': 75,
                              'initial_lp_index': 8, 'bitmaps_offset': 0x28,
                              'bitmaps_player_stride': 0x40, 'bitmaps_second_offset': 0xa8,
                              'bitmaps_size': 64},
        'runtime_validation': '尚未验证运行时结构地址、评分字段、卡片品质含义或实际结算分数',
    }


def main():
    parser = argparse.ArgumentParser(description='离线解析已支持的 Duel Links DLL')
    parser.add_argument('--dll', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    manifest = analyze_dll(args.dll)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    print('已保存静态定位结果：' + str(args.output))


if __name__ == '__main__':
    main()
