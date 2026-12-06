-- 本脚本只使用外部受检读写；不分配目标代码、不安装函数拦截。
local Trainer = {connected=false, busy=false, closed=false, logs={}, pending=nil, speed=false,
  connection_code='idle',wait_state='disconnected',wait_message='尚未连接游戏'}
local ui = {}
local updating_ui=false
local allowed = {['运行时只读验证完成']=true, ['功能实测完成']=true,
                 ['历史实测且本版静态复核通过']=true}
local pause_budget_ms=2000
local prepare_retry_limit=10
local prepare_retry_window_ms=30000
local prepare_retry_delay_ms=1000

local function fail(message) error(message, 0) end
local function connection_fail(code,message)
  Trainer.connection_code=code
  fail(message)
end
local function waiting(state,message)
  Trainer.wait_state,Trainer.wait_message=state,message
end
local function integer(value) return type(value)=='number' and math.type(value)=='integer' end
local function pointer(value) return integer(value) and value>=0x10000 and value<=0x7fffffffffff end
local function basename(path) return tostring(path):match('([^/\\]+)$') or '' end

local function check_deadline()
  if Trainer.pause_started and not Trainer.rolling_back then
    local now=getTickCount()
    if not integer(now) or now<Trainer.pause_started or now-Trainer.pause_started>pause_budget_ms then
      fail('线程暂停操作超过两秒预算；已停止提交并准备回滚')
    end
  end
end

local function log(message)
  message = tostring(message):sub(1, 1000)
  local line = os.date('%Y-%m-%d %H:%M:%S') .. ' ' .. message
  table.insert(Trainer.logs, line)
  while #Trainer.logs>150 do table.remove(Trainer.logs,1) end
  if ui.memo then pcall(function() ui.memo.Lines.Text=table.concat(Trainer.logs,'\r\n') end) end
  -- 日志为有界覆盖文件，不保存其他进程、凭据或无关内存内容。
  pcall(function()
    if type(persistTrainerLog)=='function' then
      persistTrainerLog(table.concat(Trainer.logs,'\r\n'))
      return
    end
    local origin = type(TrainerOrigin)=='string' and TrainerOrigin or ''
    if origin:lower():match('%.exe$') then origin=origin:match('^(.*[/\\])') or '' end
    if origin~='' and not origin:match('[/\\]$') then origin=origin..'\\' end
    local file=io.open(origin..'duel-score.log','wb')
    if file then file:write(table.concat(Trainer.logs,'\r\n')); file:close() end
  end)
end

local function target_pid()
  local pid=getProcessIDFromProcessName('dlpc.exe')
  if not integer(pid) or pid<=0 then connection_fail('waiting_process','游戏尚未启动，等待 dlpc.exe') end
  return pid
end

local function module_for(pid)
  local selected
  for _, module in pairs(enumModules(pid) or {}) do
    if tostring(module.Name):lower()=='duel.dll' then
      if selected then connection_fail('invalid_config','duel.dll 模块不唯一，已停止连接') end
      selected=module
    end
  end
  if not selected then connection_fail('waiting_module','已找到游戏，等待 duel.dll 加载') end
  if not pointer(selected.Address) or selected.Is64Bit~=true
      or type(selected.PathToFile)~='string' or basename(selected.PathToFile):lower()~='duel.dll' then
    connection_fail('invalid_config','无法确认 64 位 duel.dll 模块，已停止连接')
  end
  return selected
end

local function identity()
  check_deadline()
  if not Trainer.connected then fail('尚未建立有效游戏连接') end
  local alive_ok,alive=pcall(function()
    if type(isOpenedProcessAlive)=='function' then return isOpenedProcessAlive(Trainer.pid)==true end
    return target_pid()==Trainer.pid
  end)
  if getOpenedProcessID()~=Trainer.pid or not alive_ok or not alive then
    Trainer.connected=false
    connection_fail('waiting_process','游戏进程已结束或改变，等待重新连接；已禁止写入与倍速复位')
  end
  if getOpenedProcessHandle()~=Trainer.process_handle then
    Trainer.connected=false
    connection_fail('open_failed','目标进程连接句柄已改变，等待重新连接')
  end
  local ok,module=pcall(module_for,Trainer.pid)
  if not ok then
    Trainer.connected=false
    fail(module)
  end
  if module.Address~=Trainer.base or module.PathToFile~=Trainer.path then
    Trainer.connected=false
    connection_fail('waiting_module','游戏模块已重新加载，等待重新核对版本')
  end
end

local function regions()
  identity()
  local result=enumMemoryRegions()
  if type(result)~='table' or next(result)==nil then fail('无法枚举目标内存权限') end
  return result
end

local function access(address, size, writable, map)
  if not pointer(address) or not integer(size) or size<=0 or address+size<=address then
    fail('内存访问范围无效')
  end
  if address+size-1>0x7fffffffffff then fail('内存访问超出用户态地址范围') end
  local current, finish=address,address+size
  while current<finish do
    local selected
    for _, region in pairs(map) do
      if integer(region.BaseAddress) and integer(region.RegionSize)
          and region.RegionSize>0 and region.BaseAddress<=current
          and current<region.BaseAddress+region.RegionSize then
        if selected then fail('内存区域发生重叠') end
        selected=region
      end
    end
    if not selected or selected.State~=0x1000 or not integer(selected.Protect)
        or (selected.Protect & 0x101)~=0 then fail('内存未提交、不可访问或为保护页') end
    local protection=selected.Protect & 0xff
    local readable=protection==2 or protection==4 or protection==8 or protection==0x20
      or protection==0x40 or protection==0x80
    local writeable=protection==4 or protection==8 or protection==0x40 or protection==0x80
    if not readable or (writable and not writeable) then fail('内存区域权限不足') end
    current=math.min(finish, selected.BaseAddress+selected.RegionSize)
  end
end

local function read(address, size, map)
  identity()
  access(address,size,false,map)
  local bytes=readBytes(address,size,true)
  if type(bytes)~='table' or #bytes~=size then fail('内存读取不完整') end
  for _,value in ipairs(bytes) do if not integer(value) or value<0 or value>255 then fail('读取字节无效') end end
  return bytes
end

local function number(address,width,map)
  local bytes=read(address,width,map)
  local value=0
  for i=width,1,-1 do value=(value<<8)|bytes[i] end
  return value
end

local function bytes_for(value,width)
  local bytes={}
  for i=1,width do bytes[i]=(value>>((i-1)*8)) & 255 end
  return bytes
end

local function same(a,b)
  if #a~=#b then return false end
  for i=1,#a do if a[i]~=b[i] then return false end end
  return true
end

local function signature(address,hex,location,map)
  local expected={}
  if type(hex)~='string' then fail('缺少原始指令签名') end
  for byte in hex:gmatch('%S+') do
    if not byte:match('^%x%x$') then fail('指令签名格式错误') end
    expected[#expected+1]=tonumber(byte,16)
  end
  if #expected==0 then connection_fail('invalid_config','原始指令签名为空') end
  if not same(expected,read(address,#expected,map)) then
    local message='原始指令不符（'..location..'）；请关闭其他修改器并重启游戏后重试，本次没有写入'
    Trainer.connected=false
    waiting('blocked',message)
    connection_fail('signature_mismatch',message)
  end
end

local function verify_code(map)
  for name, function_info in pairs(CONFIG.functions) do
    if function_info.entry_signature_hex then
      signature(Trainer.base+function_info.entry_rva,function_info.entry_signature_hex,name..' 入口',map)
    elseif function_info.entry_rva and function_info.entry_rva~=function_info.signature_rva then
      connection_fail('invalid_config','缺少导出跳转入口签名，请重新生成版本清单')
    end
    signature(Trainer.base+function_info.signature_rva,function_info.signature_hex,name..' 函数体',map)
  end
  for _, reference in ipairs(CONFIG.root_pointer.references) do
    signature(Trainer.base+reference.instruction_rva,reference.bytes,
      (reference.export or '未知函数')..' 根指针引用',map)
  end
end

local function snapshot(map)
  local model=CONFIG.lp_model
  if type(model)~='table' or model.mask_width~=2 or model.lp_width~=4 or model.encoding~='xor'
      or not integer(model.player_stride) or model.player_stride<4 then fail('生命值模型不受支持') end
  local result={root=number(Trainer.base+CONFIG.root_pointer.rva,8,map),
    mask_pointer=number(Trainer.base+model.mask_pointer_rva,8,map),
    lp_pointer=number(Trainer.base+model.lp_pointer_rva,8,map)}
  if CONFIG.profile and CONFIG.profile.quality then
    local rare=CONFIG.rare_model
    if type(rare)~='table' or rare.element_width~=8 or rare.capacity~=512
        or rare.capacity_bytes~=4096 or rare.index_scale~=8 then fail('品质表布局不受支持') end
    result.rare_pointer=number(Trainer.base+rare.pointer_rva,8,map)
    if not pointer(result.rare_pointer) then fail('当前决斗品质表为空或无效') end
  end
  if not pointer(result.root) or not pointer(result.mask_pointer) or not pointer(result.lp_pointer)
      or result.root==result.mask_pointer or result.root==result.lp_pointer
      or result.mask_pointer==result.lp_pointer then fail('决斗结构指针为空、重叠或无效') end
  result.mask=number(result.mask_pointer,2,map)
  result.lp={}
  for player=0,1 do
    result.lp[player+1]=number(result.lp_pointer+player*model.player_stride,4,map) ~ result.mask
  end
  local layout=CONFIG.statistics_layout
  if type(layout)=='table' and integer(layout.dword_offset) and integer(layout.dword_player_stride)
      and integer(layout.initial_lp_index) then
    result.initial_lp_hint={}
    for player=0,1 do
      result.initial_lp_hint[player+1]=number(result.root+layout.dword_offset
        +player*layout.dword_player_stride+layout.initial_lp_index*4,4,map)
    end
  end
  if type(CONFIG.context_model)=='table' then
    result.context={}
    result.context_pointers={}
    for name,definition in pairs(CONFIG.context_model) do
      if definition.width~=4 or not integer(definition.offset) or definition.offset<0 then
        fail('决斗上下文模型无效')
      end
      local base=number(Trainer.base+definition.pointer_rva,8,map)
      if not pointer(base) then fail('决斗上下文指针无效') end
      local value=number(base+definition.offset,definition.width,map)
      result.context_pointers[name]=base
      result.context[name]=definition.index_mask and (value & definition.index_mask) or value
    end
  end
  return result
end

local function stable(before,after)
  if before.root~=after.root or before.mask_pointer~=after.mask_pointer
      or before.lp_pointer~=after.lp_pointer or before.mask~=after.mask
      or before.rare_pointer~=after.rare_pointer then return false end
  if before.context_pointers then
    for name,value in pairs(before.context_pointers) do
      if not after.context_pointers or after.context_pointers[name]~=value then return false end
    end
    for name,value in pairs(before.context) do
      if not after.context or after.context[name]~=value then return false end
    end
  end
  return true
end

-- Win32 线程暂停后端：只归还本工具增加的一次暂停，保留其他工具的计数。
local api={}
local function native(name,...)
  if not api[name] then
    api[name]=getAddressSafe('kernel32.'..name,true)
    if not pointer(api[name]) then fail('无法解析本机 Win32 暂停接口') end
  end
  return executeCodeLocalEx(api[name],...)
end

local function thread_ids()
  identity()
  local list=createStringlist()
  if not list then fail('无法建立线程列表') end
  local ok,result=pcall(function()
    getThreadlist(list)
    local ids={}
    for i=0,list.Count-1 do
      local text=tostring(list[i])
      local tid=tonumber(text,16)
      if not integer(tid) or tid<=0 then fail('线程 ID 格式无效') end
      ids[tid]=true
    end
    if next(ids)==nil then fail('目标线程列表为空') end
    return ids
  end)
  pcall(function() list.destroy() end)
  if not ok then fail(result) end
  return result
end

local function same_set(a,b)
  if not a or not b then return false end
  for key in pairs(a) do if not b[key] then return false end end
  for key in pairs(b) do if not a[key] then return false end end
  return true
end

local function valid_count(count)
  return integer(count) and count>=0 and count<0xffffffff
end

local function resume_threads()
  local pending=Trainer.pending
  if not pending then return true end
  local succeeded=true
  for _,entry in pairs(pending) do
    if entry.suspended and not entry.resumed then
      local ok,count=pcall(native,'ResumeThread',entry.handle)
      if ok and valid_count(count) then
        entry.resumed=true
        if count~=entry.previous+1 then
          -- 已成功归还一次计数，不能因不一致再次 ResumeThread。
          entry.count_conflict=true
          succeeded=false
        end
      else succeeded=false end
    end
    if (not entry.suspended or entry.resumed) and not entry.closed then
      local ok,result=pcall(native,'CloseHandle',entry.handle)
      if ok and result~=nil and result~=false and result~=0 then entry.closed=true else succeeded=false end
    end
    if entry.count_conflict then succeeded=false end
  end
  if succeeded then Trainer.pending=nil end
  return succeeded
end

local function suspend_threads()
  if Trainer.pending then fail('仍有待处理的线程恢复记录') end
  Trainer.pause_started=getTickCount()
  if not integer(Trainer.pause_started) then fail('无法读取暂停计时器') end
  Trainer.pending={}
  local previous
  for attempt=1,4 do
    local current=thread_ids()
    for tid in pairs(current) do
      if not Trainer.pending[tid] then
        local handle=native('OpenThread',0x802,0,tid)
        if not integer(handle) or handle<=0 then fail('无法打开目标线程，已停止') end
        local entry={handle=handle,suspended=false,resumed=false,closed=false}
        Trainer.pending[tid]=entry
        if native('GetProcessIdOfThread',handle)~=Trainer.pid then fail('线程不属于当前游戏进程') end
        local count=native('SuspendThread',handle)
        if not valid_count(count) then fail('暂停线程失败') end
        entry.previous=count
        entry.suspended=true
        check_deadline()
      end
    end
    local checked=thread_ids()
    if same_set(current,checked) and same_set(previous,checked) then return end
    previous=checked
  end
  fail('目标线程集合持续变化，已拒绝写入')
end

local function profile_reason()
  local profile=CONFIG.profile
  if type(profile)~='table' then return '评分字段尚未完成运行时验证' end
  if profile.lp_verified~=true then return '生命值模型尚未完成运行时验证' end
  if type(profile.fields)~='table' or #profile.fields==0 then return '没有已验证的评分字段' end
  if type(getThreadlist)~='function' or type(createStringlist)~='function'
      or type(executeCodeLocalEx)~='function' or type(getAddressSafe)~='function'
      or type(getTickCount)~='function' or type(getOpenedProcessHandle)~='function' then
    return '当前引擎没有可核实的 Win32 线程暂停接口'
  end
  local occupied={}
  for _,field in ipairs(profile.fields) do
    if not allowed[field.status or profile.status] or not integer(field.offset) or field.offset<0
        or field.offset>0x10000 or (field.width~=2 and field.width~=4)
        or not integer(field.value) or field.value<0 or field.value>=2^(field.width*8)
        or type(field.name)~='string' then return '字段清单包含未验证或无效条目' end
    if field.player_relative then
      local layout=CONFIG.statistics_layout or {}
      local expected=field.width==4 and layout.dword_player_stride or layout.word_player_stride
      if not integer(field.player_stride) or field.player_stride~=expected then
        return '玩家相对字段步长与静态统计布局不符'
      end
    end
    for byte=field.offset,field.offset+field.width-1 do
      if occupied[byte] then return '字段清单存在重叠' end
      occupied[byte]=true
    end
  end
  if profile.quality then
    local quality,layout=profile.quality,CONFIG.statistics_layout or {}
    if type(quality)~='table' or not allowed[quality.status]
        or not integer(quality.minimum_count) or quality.minimum_count<1 or quality.minimum_count>512
        or quality.value~=3 or layout.bitmaps_size~=64 or layout.bitmaps_player_stride~=64
        or layout.bitmaps_offset~=0x28 or layout.bitmaps_second_offset~=0xa8 then
      return '品质验证配置无效；仅支持已确认布局及品质3'
    end
  end
end

local function refresh()
  Trainer.disabled_reason=profile_reason()
  if ui.apply then ui.apply.Enabled=Trainer.connected and not Trainer.busy and not Trainer.pending
      and Trainer.disabled_reason==nil end
  if ui.status then
    ui.status.Caption=Trainer.pending and '存在未恢复线程；请处理恢复记录后再操作'
      or Trainer.disabled_reason or '字段已验证；请在决斗中手动执行一次'
  end
  if ui.speed then
    ui.speed.Enabled=Trainer.connected and not Trainer.busy and not Trainer.pending
    updating_ui=true
    ui.speed.Checked=Trainer.speed
    updating_ui=false
  end
end

function Trainer.connect()
  if Trainer.busy or Trainer.pending or Trainer.closed then return false end
  if Trainer.speed then log('请先关闭当前进程的倍速，再重新连接'); return false end
  Trainer.connection_code='connection_error'
  local ok,message=pcall(function()
    local pid=target_pid()
    Trainer.connection_code='open_failed'
    if openProcess(pid)~=true or getOpenedProcessID()~=pid then fail('打开 dlpc.exe 失败') end
    Trainer.connection_code='connection_error'
    local module=module_for(pid)
    Trainer.connection_code='file_read_failed'
    local digest,detail
    if type(hashTrainerFile)=='function' then digest,detail=hashTrainerFile(module.PathToFile)
    else digest,detail=HASH.file(module.PathToFile) end
    if not digest then fail('无法读取游戏DLL进行版本核对：'..tostring(detail or '文件读取失败')) end
    if digest~=CONFIG.dll.sha256 then
      connection_fail('unsupported_version','DLL 文件哈希不受支持，已拒绝连接；实际SHA256='..tostring(digest))
    end
    Trainer.pid,Trainer.base,Trainer.path=pid,module.Address,module.PathToFile
    Trainer.connection_code='connection_error'
    Trainer.process_handle=getOpenedProcessHandle()
    if not integer(Trainer.process_handle) or Trainer.process_handle<=0 then fail('目标进程句柄无效') end
    Trainer.connected=true
    verify_code(regions())
    Trainer.connection_code='ready'
    Trainer.auto_attempted,Trainer.auto_retry_key,Trainer.auto_success_key=nil,nil,nil
    Trainer.last_connection_error=nil
    waiting('waiting_pointer','已连接游戏，等待本场决斗指针初始化')
    log('已连接并核对 DLL 完整哈希、函数与根指针引用签名')
  end)
  if not ok then
    Trainer.connected=false
    if Trainer.connection_code~='signature_mismatch' then waiting('connecting',tostring(message)) end
    local key=tostring(Trainer.connection_code)..':'..tostring(message)
    if key~=Trainer.last_connection_error then log(message); Trainer.last_connection_error=key end
  end
  refresh()
  return ok
end

function Trainer.diagnose()
  if Trainer.busy or Trainer.pending then return false end
  local ok,result=pcall(function()
    local map=regions()
    verify_code(map)
    local before=snapshot(map)
    if not stable(before,snapshot(map)) then fail('只读采样期间指针变化，请重试') end
    log(string.format('只读诊断：根指针 0x%X；玩家 0 LP=%d；玩家 1 LP=%d',before.root,before.lp[1],before.lp[2]))
    if before.context then
      log(string.format('决斗上下文：本机玩家=%d；回合=%d；阶段=%d；结果=%d；结束标志=%d',
        before.context.local_player,before.context.turn_number,before.context.phase,
        before.context.result,before.context.finish))
    end
    if before.initial_lp_hint then
      log(string.format('初始 LP 统计提示：玩家 0=%d；玩家 1=%d。该提示不证明当前决斗状态。',
        before.initial_lp_hint[1],before.initial_lp_hint[2]))
    end
    return before
  end)
  if not ok then log(result) end
  refresh()
  return ok,result
end

local function write_checked(item,bytes,map)
  identity()
  access(item.address,#bytes,true,map)
  if writeBytes(item.address,bytes)~=#bytes or not same(read(item.address,#bytes,map),bytes) then
    fail('写入或写回核对失败')
  end
end

local function active_reason(current)
  local context=current.context
  if not context or not integer(context.turn_number) or context.turn_number<0 or context.turn_number>100
      or not integer(context.phase) or context.phase<0 or context.phase>7
      or context.result~=0 or context.finish~=0 or (context.local_player~=0 and context.local_player~=1) then
    return '当前上下文不符合进行中的决斗；已拒绝写入'
  end
  for _,lp in ipairs(current.lp) do
    if lp<100 or lp>10000000 then return '生命值不在决斗执行范围内' end
  end
  -- 开局第一个显示回合的内部编号为0。只有完成初始化、LP与独立初始统计一致时放行。
  if context.turn_number==0 then
    if context.phase~=2 or not current.initial_lp_hint then return '开局尚未完成初始化' end
    for player=1,2 do
      local initial=current.initial_lp_hint[player]
      if initial<1000 or initial>10000 or initial~=current.lp[player] then
        return '开局生命值与初始统计不符，等待有效决斗'
      end
    end
  end
end

function Trainer.apply()
  if Trainer.busy or Trainer.pending or Trainer.closed then return false end
  local reason=profile_reason()
  if reason then log(reason..'；本次没有写入'); refresh(); return false end
  Trainer.busy=true
  Trainer.quality_count=nil
  Trainer.last_attempt_writes=0
  refresh()
  local changes,attempted,quality_count={},0,nil
  local ok,message=pcall(function()
    local initial_map=regions()
    verify_code(initial_map)
    local before=snapshot(initial_map)
    suspend_threads()
    local map=regions()
    verify_code(map)
    local current=snapshot(map)
    if not stable(before,current) then fail('检查期间决斗状态或结构变化；本次尚未写入，等待稳定后重试') end
    local reason=active_reason(current)
    if reason then fail(reason) end
    local context=current.context
    local function add_bytes(address,bytes,name)
      local width=#bytes
      access(address,width,true,map)
      local item={address=address,old=read(address,width,map),new=bytes,name=name}
      for _,other in ipairs(changes) do
        if address<other.address+#other.old and other.address<address+width then fail('写入目标发生重叠') end
      end
      changes[#changes+1]=item
    end
    local function add(address,width,value,name)
      add_bytes(address,bytes_for(value,width),name)
    end
    for _,field in ipairs(CONFIG.profile.fields) do
      local offset=field.offset+(field.player_relative and context.local_player*field.player_stride or 0)
      add(current.root+offset,field.width,field.value,field.name)
    end
    if CONFIG.profile.quality then
      local layout,quality=CONFIG.statistics_layout,CONFIG.profile.quality
      local table_bytes=read(current.rare_pointer,4096,map)
      local first=read(current.root+layout.bitmaps_offset+context.local_player*64,64,map)
      local second_address=current.root+layout.bitmaps_second_offset+context.local_player*64
      local second=read(second_address,64,map)
      local used,unused={},{}
      for uid=0,511 do
        local pos=uid*8+1
        local simple=table_bytes[pos]>=1 and table_bytes[pos]<=4
        for byte=1,7 do if table_bytes[pos+byte]~=0 then simple=false end end
        if simple then
          local index,mask=uid//8+1,1<<(uid%8)
          local list=((first[index]|second[index]) & mask)~=0 and used or unused
          list[#list+1]=uid
        end
      end
      if #used+#unused<quality.minimum_count then fail('本场简单品质UID数量不足；没有执行任何写入') end
      local selected={}
      for _,uid in ipairs(used) do selected[#selected+1]=uid end
      for _,uid in ipairs(unused) do
        if #selected>=quality.minimum_count then break end
        selected[#selected+1]=uid
      end
      for _,uid in ipairs(selected) do
        table_bytes[uid*8+1]=quality.value
        local index,mask=uid//8+1,1<<(uid%8)
        second[index]=second[index]|mask
      end
      -- 整块批量提交避免逐UID读写耗尽暂停预算；未选项及复合装饰字节原样保留。
      add_bytes(current.rare_pointer,table_bytes,'本场品质表')
      add_bytes(second_address,second,'本机结算品质位图')
      quality_count=#selected
    end
    add(current.lp_pointer+context.local_player*CONFIG.lp_model.player_stride,4,8000 ~ current.mask,'本机玩家生命值')
    add(current.lp_pointer+(1-context.local_player)*CONFIG.lp_model.player_stride,4,current.mask,'对手生命值')
    -- 开始写入前，所有范围、旧值与字段必须已一次性验证完成。
    if not stable(current,snapshot(map)) then fail('准备写入期间决斗结构变化') end
    for i,item in ipairs(changes) do
      check_deadline()
      attempted=i
      write_checked(item,item.new,map)
    end
    check_deadline()
  end)
  if not ok then
    Trainer.rolling_back=true
    local rollback=true
    local map_ok,map=pcall(regions)
    if attempted>0 and not map_ok then rollback=false end
    for i=attempted,1,-1 do
      local item=changes[i]
      if map_ok then
        local restored=pcall(write_checked,item,item.old,map)
        if not restored then rollback=false end
      end
    end
    log('执行已停止：'..tostring(message))
    if not rollback then
      Trainer.rollback_failed=true
      log('数据回滚失败；保留线程暂停与句柄，禁止自动恢复运行，请保留现场并重启游戏')
    end
  end
  local resumed=true
  if not Trainer.rollback_failed then resumed=resume_threads() end
  Trainer.pause_started=nil
  Trainer.rolling_back=false
  if not resumed then log('线程恢复失败或计数冲突；保留记录供重试，禁止继续写入') end
  Trainer.busy=false
  Trainer.last_attempt_writes=attempted
  Trainer.last_attempt_error=not ok and tostring(message) or nil
  if ok and resumed then
    Trainer.quality_count=quality_count
    log('本场单次写入及恢复完成；实际结算分数仍需观察')
  end
  refresh()
  return ok and resumed and not Trainer.rollback_failed
end

function Trainer.auto_tick()
  if Trainer.pending or Trainer.rollback_failed then
    waiting('paused','存在未恢复线程或回滚失败，保持工具打开并处理恢复')
    return false,false
  end
  if Trainer.busy or Trainer.closed or not Trainer.connected then
    return false,false
  end
  local profile_error=profile_reason()
  if profile_error then
    Trainer.connection_code='invalid_config'
    waiting('blocked',profile_error)
    return false,false
  end
  local ok,current=pcall(function() return snapshot(regions()) end)
  if not ok then
    waiting(Trainer.connected and 'waiting_pointer' or 'reconnecting',
      Trainer.connected and '已连接游戏，等待本场决斗指针初始化' or tostring(current))
    return false,false -- 加载/释放中的不可读状态只等待，不暂停线程、不写入。
  end
  if current.context and (current.context.result~=0 or current.context.finish~=0) then
    Trainer.auto_attempted,Trainer.auto_retry_key,Trainer.auto_success_key=nil,nil,nil
    waiting('waiting_duel','已连接游戏，等待下一场自动决斗')
    return false,false
  end
  local key=string.format('%X:%X:%X:%X',current.root,current.lp_pointer,current.mask_pointer,current.mask)
  if Trainer.auto_success_key==key then
    waiting('processed','本场已自动处理，等待游戏判定胜利和结算')
    return false,false
  end
  if Trainer.auto_attempted==key then
    waiting('blocked','本场已停止自动重试，请查看日志；尚未写入时可手动重试')
    return false,false
  end
  if active_reason(current) then
    waiting('waiting_duel','已连接游戏，等待有效的自动决斗状态')
    return false,false
  end
  local now=getTickCount()
  if Trainer.auto_retry_key~=key then
    Trainer.auto_retry_key,Trainer.auto_retries,Trainer.auto_retry_started=key,0,now
    Trainer.auto_retry_at=nil
  end
  if Trainer.auto_retry_at and now<Trainer.auto_retry_at then
    waiting('preparing_retry','决斗正在切换状态，稍后自动重试')
    return false,false
  end
  if Trainer.auto_retries>=prepare_retry_limit or now-Trainer.auto_retry_started>=prepare_retry_window_ms
      or now<Trainer.auto_retry_started then
    Trainer.auto_attempted=key
    waiting('blocked','本场准备重试已到上限，请查看日志后重试')
    return false,false
  end
  Trainer.auto_retries=Trainer.auto_retries+1
  local success=Trainer.apply()
  if Trainer.connection_code=='signature_mismatch' then return true,false end
  if success or Trainer.last_attempt_writes>0 or Trainer.pending then
    Trainer.auto_attempted=key
    if success then Trainer.auto_success_key=key end
  else
    Trainer.auto_retry_at=getTickCount()+prepare_retry_delay_ms
  end
  if success then
    waiting('processed','本场已自动处理，等待游戏判定胜利和结算')
    log('已自动处理本场新决斗')
  else
    waiting(Trainer.pending and 'paused' or 'preparing_retry',
      Trainer.last_attempt_error or '本场准备未完成，等待稳定后重试')
  end
  return true,success
end

function Trainer.retry_resume()
  if Trainer.rollback_failed then log('数据回滚未完成，禁止自动恢复运行'); return false end
  local result=resume_threads()
  log(result and '线程暂停计数已归还' or '仍有未恢复的线程记录')
  refresh()
  return result
end

function Trainer.set_speed(enabled)
  if Trainer.pending or Trainer.busy then return false end
  local ok,message=pcall(function()
    identity()
    speedhack_setSpeed(enabled and 4 or 1)
    Trainer.speed=enabled
    log(enabled and '已请求当前进程四倍速' or '已请求当前进程恢复一倍速')
  end)
  if not ok then log(message) end
  refresh()
  return ok
end

function Trainer.close()
  if Trainer.busy then return false end
  if Trainer.pending and not Trainer.retry_resume() then return false end
  if Trainer.speed and not Trainer.set_speed(false) then
    -- 不能把旧进程的倍速复位发送给新进程。
    log('旧目标已改变，未向新进程发送倍速复位')
  end
  if ui.timer then ui.timer.Enabled=false; ui.timer.destroy() end
  if ui.hotkey then ui.hotkey.destroy() end
  Trainer.closed=true
  return true
end

if type(createForm)=='function' then
  ui.form=createForm(false)
  ui.form.Caption='评分修改器修复版（验证中）'
  ui.form.Width=720; ui.form.Height=510; ui.form.Position='poScreenCenter'
  local function control(create,caption,x,y,width)
    local item=create(ui.form)
    item.Caption=caption; item.Left=x; item.Top=y; item.Width=width; item.Height=30
    return item
  end
  ui.connect=control(createButton,'连接游戏',16,16,130)
  ui.connect.OnClick=Trainer.connect
  ui.diagnose=control(createButton,'只读诊断',160,16,130)
  ui.diagnose.OnClick=Trainer.diagnose
  ui.apply=control(createButton,'本场执行一次（F8）',304,16,190)
  ui.apply.OnClick=Trainer.apply
  ui.resume=control(createButton,'重试恢复线程',508,16,180)
  ui.resume.OnClick=Trainer.retry_resume
  local quality=CONFIG.profile and CONFIG.profile.quality
  ui.mirror=control(createButton,quality and ('本场品质统计：至少'..quality.minimum_count..'个UID')
      or '品质统计：此配置未启用',16,62,300)
  ui.mirror.Enabled=false
  ui.speed=control(createCheckBox,'当前进程四倍速',340,62,260)
  ui.speed.OnChange=function() if not updating_ui then Trainer.set_speed(ui.speed.Checked) end end
  ui.status=control(createLabel,'',16,105,670)
  ui.status.Height=48; ui.status.WordWrap=true
  ui.memo=createMemo(ui.form)
  ui.memo.Left=16; ui.memo.Top=160; ui.memo.Width=670; ui.memo.Height=290; ui.memo.ReadOnly=true
  ui.form.OnClose=function()
    if not Trainer.close() then return caNone end
    -- 独立启动器会等待引擎退出；只销毁自建窗体会遗留后台引擎进程。
    if type(closeCE)=='function' then closeCE() end
    return caFree
  end
  ui.timer=createTimer(ui.form,false)
  ui.timer.Interval=1000
  ui.timer.OnTimer=function()
    if Trainer.connected and not Trainer.busy and not Trainer.pending then
      local ok,message=pcall(identity)
      if not ok then log(message); refresh() end
    end
  end
  ui.timer.Enabled=true
  ui.hotkey=createHotkey(function() if ui.apply.Enabled then Trainer.apply() end end,0x77)
  ui.form.show()
end
Trainer.ui=ui
DuelScoreTrainer=Trainer -- 保留可调试的控制器引用，与独立引擎脚本返回值的处理方式无关。
refresh()
log('控制器已启动；自动模式会等待有效新决斗，实际分数以游戏结算为准。')
return Trainer
