let memory=[], memoryIndex=0, memoryEdit=false
const memButton=(label,fn)=>{
  const b=el('button',label)
  b.onclick=fn
  return b
}
function refreshMemory() {
  const summary=$('memorySummary'),issues=$('issues'), inspector=$('inspector')
  issues.replaceChildren()
  inspector.replaceChildren()
  memoryEdit=false
  if(stale) {
    summary.textContent='原文或边界已修改，请重新拆集后检查。'
    return
  }
  const {rows,orphans}=Continuity.scenes(episodes,draft,cast,memory)
  const {issues:alerts,snapshot}=Continuity.evaluate(rows)
  const count=rows.reduce((n,x)=>n+x.events.length,0)
  const flash=rows.filter(x=>x.time===null)
  summary.textContent=rows.length?
    '本地规则 · '+count+' 条事件 · '+alerts.length+' 条提示 · '+flash.length+' 处时间待定 · '+orphans.length+' 条待重绑':
    '生成分集后自动检查，也可为手动目录添加事件。'
  const allowed=()=>!memoryEdit||confirm('放弃尚未锁定的事件修改？')
  function jump(row) {
    if(!allowed()) return
    memoryEdit=false
    memoryIndex=row.order
    inspect(row)
    inspector.scrollIntoView({block:'center'})
  }
  for(const alert of alerts) {
    const block=el('article','')
    const {row,event,prior}=alert
    block.append(el('strong',event.kind+' · '+event.key+'　'+alert.reason))
    for(const source of [row,prior].filter(Boolean)) {
      const go=memButton(source.label+(source.line?' · 原文 '+source.line+' 行':''),()=>jump(source))
      block.append(go,el('span',source.source.slice(0,130)||'手动事件'))
    }
    block.append(el('small',alert.tip))
    issues.append(block)
  }
  for(const row of flash) {
    issues.append(memButton(row.label+' · 闪回未定位，主线状态暂不计入',()=>jump(row)))
  }
  function discard(note) {
    memory=memory.filter(x=>x!==note)
    change();refreshMemory()
  }
  for(const orphan of orphans) {
    const block=el('article','')
    block.append(el('strong','原镜头已变动 · 暂停使用这条记忆'),
      el('p',orphan.source.slice(0,100)||'手动目录'),
      el('small',orphan.events.map(e=>e.key+' '+e.value).join('，')||'已屏蔽识别'))
    if(rows.length) block.append(memButton('绑定到下方选中镜头',()=>{
      if(!allowed()) return
      const row=rows[memoryIndex]
      if(memory.some(m=>m!==orphan&&m.ep===row.ep&&m.shot===row.shot)) {
        say('目标镜头已有锁定记录，请先解除',true)
        return
      }
      if(!confirm('将旧事件绑定到 '+row.label+'？')) return
      Object.assign(orphan,{ep:row.ep,shot:row.shot,source:row.source})
      change();refreshMemory()
    }))
    block.append(memButton('移除旧记录',()=>{
      if(allowed()&&confirm('移除该条旧记忆？')) discard(orphan)
    }))
    issues.append(block)
  }
  function inspect(row) {
    inspector.replaceChildren()
    const byEpisode=rows.filter(x=>x.ep===row.ep)
    const ep=selectField('检查集数',episodes.map((e,i)=>[e.id,'第 '+(i+1)+' 集 '+e.title]),row.ep)
    const shot=selectField('检查镜头',byEpisode.map(x=>[x.order,x.label+(x.events.length?' · '+x.events.length+' 事件':'')]),row.order)
    const switches=el('div','')
    switches.className='bind'
    ep.onchange=()=>{jump(rows.find(x=>x.ep===ep.value));ep.value=row.ep}
    shot.onchange=()=>{jump(rows[+shot.value]);shot.value=row.order}
    switches.append(ep,shot,el('small',row.locked?'人工锁定':'规则识别'))
    if(row.line) switches.append(memButton('原文 '+row.line+' 行',()=>locate(row.line)))
    inspector.append(switches,el('blockquote',row.source||'手动目录 · 本集仅记录人工事件'))
    const table=el('div','')
    table.className='states'
    table.append(el('strong','状态与来源'),el('strong','进入镜头'),el('strong','离开镜头'))
    const states=snapshot(row)
    for(const state of states) {
      table.append(el('span',state.key))
      for(const entry of [state.before,state.after]) {
        table.append(entry?memButton(entry.value+' · '+entry.row.label,()=>jump(entry.row)):el('small','未记录'))
      }
    }
    if(states.length) inspector.append(table)
    else inspector.append(el('small','该时点尚未记录状态。'))
    const time=selectField('故事时间',[['0','跟随播出顺序'],['unknown','闪回 · 时间待定'],
      ...episodes.map((e,i)=>[i+1,'故事时间 · 第 '+(i+1)+' 集之前'])],row.time??'unknown')
    inspector.append(el('h3','事件与故事时间'),time,
      el('p','变化会更新状态，核对只检查矛盾。角色按故事时间，观众和伏笔按播出顺序。'))
    const mark=()=>{memoryEdit=true;change();say('请先点击「锁定并检查」，再保存版本')}
    time.onchange=mark
    const events=el('div','')
    inspector.append(events)
    const examples={'伤势':'林夏/左手','道具':'车钥匙','关系':'林夏/陆沉','角色知情':'林夏/密信','观众知情':'密信','伏笔':'怀表'}
    const values={'伤势':'受伤或健康','道具':'持有人姓名','关系':'夫妻','角色知情':'已知或未知','观众知情':'已知或未知','伏笔':'埋下或回收'}
    const addEvent=e=>{
      const line=el('div','')
      line.className='event'
      const kind=selectField('记忆类别',Continuity.kinds.map(k=>[k,k]),e.kind)
      const op=selectField('事件操作',[['set','变化'],['check','核对']],e.op)
      const key=el('input',''),value=el('input','')
      key.setAttribute('aria-label','记忆对象')
      value.setAttribute('aria-label','事件状态')
      key.value=e.key; value.value=e.value
      key.maxLength=value.maxLength=160
      function hints() {
        key.placeholder=examples[kind.value]
        value.placeholder=values[kind.value]
      }
      hints()
      kind.onchange=hints
      line.oninput=mark
      line.append(kind,key,op,value,memButton('移除',()=>{line.remove();mark()}))
      events.append(line)
    }
    for(const e of row.events) addEvent(e)
    const actions=el('div','')
    actions.className='bind'
    actions.append(memButton('＋ 事件',()=>{
      addEvent({kind:'伤势',key:'',op:'set',value:''});mark()
    }),memButton('锁定并检查',()=>{
      const entries=[]
      for(const line of events.children) {
        const [kind,key,op,value]=Array.from(line.children).map(c=>c.value?.trim())
        if(!key||!value) {say('请填写记忆对象与事件状态',true);return}
        entries.push({kind,key,op,value})
      }
      const previous=memory.find(x=>x.ep===row.ep&&x.shot===row.shot)
      if(previous&&previous.source!==row.source) {say('请先处理待重绑的旧记录',true);return}
      memory=memory.filter(x=>x!==previous)
      memory.push({ep:row.ep,shot:row.shot,source:row.source,
        time:time.value==='unknown'?null:Number(time.value),events:entries})
      change();refreshMemory()
    }),memButton('撤回编辑',()=>inspectAgain()))
    function inspectAgain() {memoryEdit=false;inspect(row)}
    if(row.locked) actions.append(memButton('解除锁定',()=>{
      if(allowed()&&confirm('恢复该镜头的自动识别结果？'))
        discard(memory.find(x=>x.ep===row.ep&&x.shot===row.shot))
    }))
    inspector.append(actions)
  }
  if(rows.length) {
    memoryIndex=Math.min(memoryIndex,rows.length-1)
    inspect(rows[memoryIndex])
  }
}
$('replay').onclick=()=>{
  if(!memoryEdit||confirm('放弃未锁定的事件修改并重查？')) refreshMemory()
}
document.addEventListener('click',event=>{
  if(memoryEdit && event.target.closest('#plan,#manual,#add,.ep button,#mark,#rules button')) {
    event.preventDefault()
    event.stopPropagation()
    say('请先锁定或撤回正在编辑的记忆事件',true)
    $('inspector').scrollIntoView({block:'center'})
  }
},true)
$('roles').addEventListener('change',()=>{if(!memoryEdit) refreshMemory()})
$('roles').addEventListener('click',e=>{
  if(e.target.tagName==='BUTTON'&&!memoryEdit) refreshMemory()
})
act(()=>openSeason())
