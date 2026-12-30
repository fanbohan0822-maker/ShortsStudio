let draft=null, rules=[], stale=false, line=1, markedStory=''
const storyBox=$('story')
const seconds=f=>(f/30).toFixed(1)+' 秒'
function el(type,text) {
  const node=document.createElement(type)
  node.textContent=text
  return node
}
function locate(n) {
  const lines=storyBox.value.split('\n')
  const start=lines.slice(0,n-1).reduce((s,t)=>s+t.length+1,0)
  storyBox.focus()
  storyBox.setSelectionRange(start,start+(lines[n-1]||'').length)
  storyBox.scrollIntoView({block:'center'})
  selected()
}
function selected() {
  line=storyBox.value.slice(0,storyBox.selectionStart).split('\n').length
  $('lineLabel').textContent='第 '+line+' 行'
  const rule=rules.find(r=>r.line===line)
  $('mode').value=rule?.mode||'auto'
  $('lock').checked=!!rule?.lock
}
for(const event of ['click','keyup','select']) storyBox.addEventListener(event,selected)
function updatePanel() {
  $('manual').hidden=!draft&&!stale
  $('add').hidden=!!draft
  $('plan').textContent=draft?'重新拆集':'生成分集草案'
  $('rules').replaceChildren()
  for(const r of rules) {
    const row=el('div','')
    row.className='rule'
    const name=Array.from($('mode').options).find(o=>o.value===r.mode).text
    const go=el('button','第 '+r.line+' 行 · '+name+(r.lock?' · 已锁定对白':'')+(r.review?' · 请重新标记':''))
    go.onclick=()=>locate(r.line)
    row.append(go,button('移除标记',()=>{
      rules=rules.filter(item=>item!==r)
      invalidate(); selected(); change()
    }))
    $('rules').append(row)
  }
  const report=$('report')
  report.replaceChildren()
  if(stale) report.append(el('p','原文或标记有变动。请核对标记行号，重新拆集后保存。'))
  else if(draft) {
    report.append(el('p',draft.method+' · '+episodes.length+' 集 · 合计约 '+seconds(draft.total)+' · 30 fps'))
    if(draft.remainder) {
      const rest=draft.remainder
      report.append(el('p','本季已满，原文第 '+rest.line+' 行、第 '+(rest.start+1)+' 字符起待下季处理，原文完整保留。'))
    }
  }
}
function resetPlan(value) {
  markedStory=storyBox.value
  draft=value||null
  rules=draft?.rules.slice()||[]
  stale=false
  selected()
  updatePanel()
}
function invalidate() {
  if(!draft&&!rules.length&&!stale) return
  if(rules.length && markedStory!==storyBox.value) {
    const before=markedStory.split('\n'), after=storyBox.value.split('\n')
    let prefix=0, suffix=0
    const size=Math.min(before.length,after.length)
    while(prefix<size && before[prefix]===after[prefix]) prefix++
    while(suffix<size-prefix && before.at(-1-suffix)===after.at(-1-suffix)) suffix++
    rules=rules.map(rule=>{
      if(rule.line<=prefix) return rule
      if(rule.line>before.length-suffix) return {...rule,line:rule.line+after.length-before.length}
      return {...rule,review:true}
    })
  }
  markedStory=storyBox.value
  stale=true
  if(!memoryEdit) refreshMemory()
  updatePanel()
}
storyBox.addEventListener('input',invalidate)
$('mark').onclick=()=>{
  const original=storyBox.value.split('\n')[line-1]
  if(!original?.trim()) return say('请先在非空故事行中点击定位',true)
  const mode=$('mode').value, lock=$('lock').checked
  markedStory=storyBox.value
  rules=rules.filter(r=>r.line!==line)
  if(mode!=='auto'||lock) rules.push({mode,line,lock,original:lock?original:undefined})
  invalidate()
  change()
}
$('manual').onclick=()=>{
  if(!confirm('保留集名和原文，移除当前草案和所有标记？已保存的历史版本仍可恢复。')) return
  resetPlan(null); draw(); change()
}
function drawOutline(item) {
  const panel=el('details','')
  panel.className='outline'
  const first=item.shots[0], last=item.shots.at(-1)
  panel.append(el('summary',first.chapter+' · 段 '+first.paragraph+'–'+last.paragraph+
    ' · '+item.shots.length+' 镜 · '+seconds(item.frames)))
  for(const [label,text] of [['开场',item.opening],['目标线索',item.goal],['冲突线索',item.conflict],
      ['结尾',item.ending],['人物候选',item.people.join('、')||'待确认']]) {
    panel.append(el('p',label+'　'+text))
  }
  const shots=el('div','')
  panel.append(shots)
  panel.ontoggle=()=>{
    if(!panel.open||shots.childElementCount) return
    item.shots.forEach((s,i)=>{
      const go=el('button','原文 '+s.line+' 行')
      go.onclick=()=>locate(s.line)
      const row=el('div','')
      row.className='shot'
      row.append(go,el('small','镜 '+(i+1)+' · '+s.view+' · '+seconds(s.frames)+(s.locked?' · 锁定对白':'')),el('p',s.text))
      shots.append(row)
    })
  }
  $('episodes').append(panel)
}
$('plan').onclick=()=>act(async()=>{
  if(!draft && episodes.length && !confirm('用自动草案替换手动分集目录？请先保存需要保留的版本。')) return
  try {
    if(rules.some(r=>r.review)) throw Error('标记所在段落已被修改。请展开「调整分集边界与对白」，移除或重新应用标记。')
    const result=await api('plan',{story:storyBox.value,rules})
    const candidates=await api('candidates',{story:storyBox.value})
    const previous=new Map(episodes.map((e,i)=>[e.id,draft?.items[i]]))
    const reuse=new Map()
    draft?.items.forEach((item,i)=>{
      if(!reuse.has(item.key)) reuse.set(item.key,[])
      reuse.get(item.key).push(episodes[i])
    })
    episodes=result.items.map(item=>reuse.get(item.key)?.shift()||{title:'',id:newId()})
    resetPlan(result)
    const scan=new Set()
    for(const [i,ep] of episodes.entries()) {
      const old=previous.get(ep.id)
      if(!old) scan.add(ep.id)
      else if(reconcileShots(cast,ep.id,old,result.items[i])) scan.add(ep.id)
    }
    applyCandidates(candidates,scan)
    draw(); change()
    $('report').append(el('p','请检查下方分集并点击「保存版本」。'))
  } catch(e) {
    $('report').textContent=e.message
    throw e
  }
})
