const $ = id => document.getElementById(id)
let current = {}, episodes = [], library = [], dirty = false, epoch = 0
const say = (text, error=false) => {
  $('msg').textContent = text
  $('msg').classList.toggle('error', error)
}
async function api(op, fields={}) {
  const res = await fetch('/api', {method:'POST', headers:{'Content-Type':'application/json'},
    body:JSON.stringify({...fields, op})})
  const data = await res.json()
  if (!res.ok) throw Error(data.error || '请求失败')
  return data
}
let busy = false
async function act(fn) {
  if (busy) return
  busy = true
  document.querySelector('.layout').inert = true
  try { await fn() } catch(e) { say(e.message, true) }
  finally { busy = false; document.querySelector('.layout').inert = false }
}
function button(label, fn) {
  const b = document.createElement('button')
  b.textContent = label
  b.onclick = () => act(fn)
  return b
}
function change() {
  invalidateQuote()
  dirty = true
  say('有未保存的修改')
  $('chars').textContent = $('story').value.length.toLocaleString()+' 字符'
}
function leave() { return !dirty || confirm('放弃尚未保存的修改？') }
window.onbeforeunload = e => { if(dirty) {e.preventDefault(); e.returnValue = true} }
$('editor').oninput = event => {
  if (!event.target.closest('#roles,#memory,#providers,#productionEpisode,#productionStage,#finishLanguage,#writerEngine')) change()
}
function insert(i) {
  if(episodes.length >= 100) return say('每季最多 100 集', true)
  episodes.splice(i,0,{title:''})
  draw()
  change()
}
function draw() {
  for(const ep of episodes) if(!ep.id) ep.id=newId()
  syncRoles()
  refreshMemory()
  $('count').textContent = '分集目录 · '+episodes.length+' / 100'
  $('episodes').replaceChildren()
  episodes.forEach((ep,i) => {
    const row = document.createElement('div')
    row.className = 'ep'
    const tag = document.createElement('small')
    tag.textContent = 'E'+String(i+1).padStart(3,'0')
    const input = document.createElement('input')
    input.placeholder = '分集标题'
    input.setAttribute('aria-label',tag.textContent+' 标题')
    input.maxLength = 120
    input.value = ep.title
    input.oninput = () => ep.title = input.value
    row.append(tag,input)
    if (!draft) row.append(button('前插',()=>insert(i)),button('移除',()=>{
      episodes.splice(i,1); draw(); change()
    }))
    $('episodes').append(row)
    if(draft) drawOutline(draft.items[i])
  })
}
async function refresh() {
  library = await api('list')
  $('list').replaceChildren()
  $('archived').replaceChildren()
  for(const p of library) {
    const b = button(p.title,()=>{ if(leave()) return openSeason(p.id) })
    b.className = 'item'+(p.id===current.id?' current':'')
    const info = document.createElement('small')
    info.textContent = '第 '+p.season+' 季 · '+p.count+' 集 · '+p.id.slice(0,5)
    b.append(document.createElement('br'),info)
    $(p.archived?'archived':'list').append(b)
  }
}
async function index(data, token) {
  let p = data.progress
  while(token === epoch) {
    $('progress').textContent = p.done===p.total ? (p.total?'索引完成':'') : '正在索引 '+p.done+' / '+p.total
    if(p.done===p.total) break
    p = await api('step',{id:data.id,source:data.source})
  }
}
async function openSeason(id, parent=null) {
  const data = id ? await api('open',{id}) : {season:1}
  if(parent) {
    const related = library.filter(p=>p.project===parent.project).map(p=>p.season)
    Object.assign(data,{parent:parent.id,title:parent.title,season:Math.max(parent.season,...related)+1})
  }
  current = data
  epoch++
  episodes = data.episodes || []
  cast=data.cast||[]
  memory=data.memory||[]
  loadPricing(data.pricing)
  memoryIndex=0
  activeRole=cast[0]
  activeLook=activeRole?.looks[0]
  $('castNote').textContent=''
  for(const key of ['title','brief','story','season']) $(key).value = data[key] ?? ''
  $('tools').hidden = !id
  $('tag').textContent = id ? '第 '+data.season+' 季 / 版本 '+data.rev : parent?'新建季':'新建项目'
  $('heading').textContent = data.title || '创建第一季'
  $('archive').textContent = data.archived?'取消归档':'归档'
  $('history').replaceChildren(...(data.history||[]).map(h=>new Option('版本 '+h.rev+' · '+h.stamp+' UTC',h.rev)))
  $('restore').disabled = data.rev===1
  $('progress').textContent = ''
  scripts=data.scripts||{}
  showScripts()
  $('deliveryReport').replaceChildren()
  $('deliveryMode').value='export'
  $('deliveryMode').onchange()
  for(const id of ['deliveryKids','deliveryTime','deliveryDescription']) $(id).value=''
  refreshProduction()
  resetQueue()
  resetPlan(data.draft)
  draw()
  change()
  dirty=false
  say('')
  if(id) index(data,epoch).catch(()=>{if(current===data) say('索引暂停，重新打开此季可继续',true)})
  await refresh()
}
async function save(archive=false) {
  if(memoryEdit) {
    $('inspector').scrollIntoView({block:'center'})
    throw Error('请先锁定或撤回正在编辑的记忆事件')
  }
  if(stale) throw Error('原文或标记已变更，请先重新拆集或转为手动目录')
  const data = {id:current.id,parent:current.parent,rev:current.rev,title:$('title').value,
    rules:draft ? draft.rules : null,cast,memory,scripts,pricing:prices,
    season:Number($('season').value),brief:$('brief').value,episodes,
    archived:archive?!current.archived:current.archived}
  if(current.story!==$('story').value) data.story=$('story').value
  const result = await api('save',data)
  dirty=false
  await openSeason(result.id)
  say('已保存到本机 · 版本 '+result.rev)
}
$('save').onclick=()=>act(()=>save())
$('archive').onclick=()=>act(()=>save(true))
$('add').onclick=()=>insert(episodes.length)
$('new').onclick=()=>act(()=>{if(leave()) return openSeason()})
$('next').onclick=()=>act(()=>{if(leave()) return openSeason(null,current)})
$('restore').onclick=()=>act(async()=>{
  if(!leave()) return
  const old=await api('open',{id:current.id,version:Number($('history').value)})
  old.cast??=[]
  old.memory??=[]
  old.pricing??={}
  await api('save',{...old,rev:current.rev,archived:current.archived})
  await openSeason(current.id)
  say('已复制为新版本，历史记录已保留')
})
$('load').onclick=()=>$('file').click()
$('file').onchange=()=>act(async()=>{
  const file=$('file').files[0]
  $('file').value=''
  if(!file || ($('story').value && !confirm('用文件替换当前原文？'))) return
  if(file.size>20000000) throw Error('文件过大，请分季导入')
  let text
  try { text=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer()) }
  catch { throw Error('请使用 UTF-8 文本') }
  $('story').value=text
  invalidate()
  change()
})
$('export').onclick=()=>act(async()=>{
  if(dirty) return say('请先保存当前版本',true)
  const data=await api('export',{id:current.id})
  const a=document.createElement('a')
  a.href=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}))
  a.download='season-'+current.id+'-v'+data.rev+'.json'
  a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),3000)
  say('已导出剧名、集名及编号，不含原文和改编要求')
})
