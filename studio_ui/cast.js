let cast=[],activeRole,activeLook
const note=text=>$('castNote').textContent=text
const shortName=r=>r.name+' · '+r.id.slice(0,5)
function pickRole(r,v=r?.looks[0]) {
  activeRole=r
  activeLook=v
  showCast()
}
function syncRoles() {
  const removed=pruneCast(cast,episodes,draft)
  if(removed) note('目录已改变，'+removed+' 条旧出场记录失效。请核对新镜头的造型。')
  showCast()
}
function applyCandidates(result,subset=null) {
  const was=cast.length
  scanRoles(cast,result.items,episodes,draft,subset)
  activeRole??=cast[0]
  activeLook??=activeRole?.looks[0]
  note('新增 '+(cast.length-was)+' 名候选。仅按明确名称匹配，重名需手动分配。'+
    (result.truncated?'本次仅提取前 200 名。':''))
}
$('scan').onclick=()=>act(async()=>{
  if(stale) return note('原文已变化，请先重新拆集。')
  if(!storyBox.value.trim()) return note('请先输入故事。')
  applyCandidates(await api('candidates',{story:storyBox.value}))
  change();showCast()
})
$('createRole').onclick=()=>{
  if(cast.length>=500) return note('角色数量已达上限')
  const r=makeRole()
  cast.push(r)
  change();pickRole(r)
}
function selectField(title,options,value) {
  const s=el('select','')
  s.setAttribute('aria-label',title)
  for(const [id,label] of options) s.add(new Option(label,id))
  if(value!==undefined) s.value=value
  return s
}
function textField(label,obj,key) {
  const wrap=el('label',label)
  const box=el('input','')
  box.value=obj[key]
  box.maxLength=key==='name'?80:500
  box.oninput=()=>{
    change()
    if(obj===activeRole) {obj[key]=box.value;roster()}
    else {
      editLook(activeRole,obj,key,box.value)
      if(key==='label') {
        const menu=$('card').querySelector('select')
        menu.selectedOptions[0].text='V'+(menu.selectedIndex+1)+' · '+obj.label
        for(const row of $('card').querySelectorAll('[data-ref]')) {
          if(activeRole.refs[Number(row.dataset.ref)].look===obj.id)
            row.querySelector('small').textContent='V'+(menu.selectedIndex+1)+' '+obj.label
        }
      }
      updateFlags()
    }
  }
  wrap.append(box)
  return wrap
}
function roster() {
  $('castTitle').textContent='角色资产库 · '+cast.length
  $('roster').replaceChildren()
  for(const r of cast) {
    const b=button(shortName(r),()=>pickRole(r))
    b.className=r===activeRole?'chosen':''
    b.append(el('small',r.looks.length+' 个造型 · '+r.refs.length+' 处出场'))
    $('roster').append(b)
  }
}
function updateFlags() {
  const flags=$('flags')
  if(!flags) return
  const affected=activeRole.refs.filter(r=>r.dirty)
  flags.textContent=affected.length?'待复核 '+affected.length+' 处 · '+affected.slice(0,8).map(refName).join('、')+(affected.length>8?'…':''):'暂无待复核镜头'
  for(const box of $('card').querySelectorAll('[data-ref]')) {
    box.classList.toggle('pending',activeRole.refs[Number(box.dataset.ref)].dirty)
  }
}
function mediaField(role,v,key,title) {
  const area=el('div','')
  area.className='asset'
  area.append(el('strong',title))
  if(v[key]) {
    const preview=el(key==='image'?'img':'audio','')
    preview.src='/media/'+v[key]
    if(key==='sound') preview.controls=true
    else preview.alt='角色参考图'
    preview.onerror=()=>note(title+' 无法预览，请检查或更换文件。')
    area.append(preview)
  } else area.append(el('small','缺失 · '+(key==='image'?'PNG / JPEG':'WAV / MP3')))
  const file=el('input','')
  file.type='file'
  file.accept=key==='image'?'image/png,image/jpeg':'audio/mpeg,audio/wav,audio/x-wav'
  file.setAttribute('aria-label',title)
  file.onchange=()=>act(async()=>{
    const f=file.files[0]
    if(!f) return
    if(f.size>12*1024*1024) return note('文件过大，每份素材最多 12 MB')
    const bytes=await new Promise((resolve,reject)=>{
      const reader=new FileReader()
      reader.onerror=()=>reject(Error('无法读取素材'))
      reader.onload=()=>resolve(reader.result.split(',')[1])
      reader.readAsDataURL(f)
    })
    try {
      const media=await api('media',{bytes,mime:f.type})
      if(media.key!==v[key]) {
        editLook(role,v,key,media.key)
        v[key+'Scope']='none'
        change();showCast()
        note('已存入本机，新素材权限待确认。请保存版本。')
      }
    } catch(e) {note(e.message)}
  })
  const scope=selectField(title+'权限',[['none','未授权'],['local','限本机'],['approved','已确认可用于制作']],v[key+'Scope'])
  scope.disabled=!v[key]
  scope.onchange=()=>{editLook(role,v,key+'Scope',scope.value);change();updateFlags()}
  area.append(file,scope)
  if(v[key]) area.append(button('移除引用',()=>{
    editLook(role,v,key,'');v[key+'Scope']='none';change();showCast()
  }))
  return area
}
function refName(ref) {
  return 'E'+String(episodes.findIndex(ep=>ep.id===ref.episode)+1).padStart(3,'0')+
    (ref.shot?' 镜'+ref.shot:' 整集')
}
function bindings(card,r,v) {
  card.append(el('h3','出场与造型分配'))
  const controls=el('div','')
  controls.className='bind'
  const ep=selectField('起始集',episodes.map((e,i)=>[i,'第 '+(i+1)+' 集']))
  const scope=selectField('应用范围',[['all','仅此集'],['onward','从此集起'],['one','单个镜头']])
  const shot=selectField('镜头编号',[])
  function options() {
    shot.hidden=scope.value!=='one'
    shot.replaceChildren()
    draft?.items[+ep.value]?.shots.forEach((s,i)=>shot.add(new Option('镜'+(i+1)+' '+s.text.slice(0,15),i+1)))
  }
  ep.onchange=scope.onchange=options
  options()
  controls.append(ep,scope,shot,button('应用当前造型',()=>{
    if(stale) return note('请先重新拆集')
    const start=Number(ep.value)
    if(scope.value==='one') {
      if(!shot.value) return note('请先生成分集草案')
      assign(r,episodes[start].id,+shot.value,v.id)
    } else {
      let count=0
      const end=scope.value==='onward'?episodes.length:start+1
      for(let i=start;i<end;i++) {
        const id=episodes[i].id
        const refs=r.refs.filter(ref=>ref.episode===id)
        if(refs.length) {
          for(const ref of refs) assign(r,id,ref.shot,v.id)
          count+=refs.length
        } else if(scope.value==='all'||!draft) {
          if(draft) draft.items[i].shots.forEach((s,j)=>assign(r,id,j+1,v.id))
          else assign(r,id,0,v.id)
          count++
        }
      }
      if(!count) return note('范围内没有该角色的出场镜头，请先绑定单镜。')
    }
    change();showCast()
  }))
  card.append(controls,el('small','整集调整已绑定镜头。未出场时「仅此集」会添加全集镜头。橙色表示待复核。'))
  const flags=el('p','')
  flags.id='flags'
  card.append(flags)
  const list=el('div','')
  list.className='refs'
  const selected=new Set()
  r.refs.forEach((ref,index)=>{
    const row=el('div','')
    row.dataset.ref=index
    const check=el('input','')
    check.type='checkbox'
    check.onchange=()=>check.checked?selected.add(ref):selected.delete(ref)
    const label=el('label','')
    label.append(check,' '+refName(ref))
    const version=r.looks.findIndex(l=>l.id===ref.look)
    row.append(label,el('small','V'+(version+1)+' '+r.looks[version].label))
    if(ref.shot) {
      const s=draft.items[episodes.findIndex(e=>e.id===ref.episode)].shots[ref.shot-1]
      row.append(el('small',s.text.slice(0,32)))
    }
    list.append(row)
  })
  card.append(list)
  if(r.refs.length) {
    const actions=el('div','')
    actions.className='bind'
    actions.append(button('选中项已复核',()=>{
      for(const x of selected) x.dirty=false
      change();showCast()
    }),button('拆为同名角色',()=>{
      if(!selected.size||cast.length>=500) return note('请勾选要拆出的出场记录，并检查角色上限。')
      const other=splitRole(r,selected)
      cast.push(other);change();pickRole(other)
      note('已拆为独立角色，素材权限已重置。可修改名称或保留同名。')
    }),button('解绑选中项',()=>{
      r.refs=r.refs.filter(x=>!selected.has(x));change();showCast()
    }))
    card.append(actions)
  }
  updateFlags()
}
function showCast() {
  roster()
  const card=$('card'),r=activeRole,v=activeLook
  card.replaceChildren()
  if(!r) {
    card.append(el('small','生成分集时自动提取候选。也可先导入原文，或手动新建角色。'))
    return
  }
  card.append(textField('角色名',r,'name'),textField('别名 · 用顿号或逗号分隔',r,'aliases'))
  const evidence=el('details','')
  evidence.append(el('summary','查看原文证据'))
  evidence.ontoggle=()=>{
    if(!evidence.open) return
    evidence.replaceChildren(evidence.firstChild)
    const names=namesOf(r)
    let found=0, n=0
    for(const text of storyBox.value.split('\n')) {
      n++
      if(!names.some(name=>mentions(text,name))) continue
      const line=n
      const go=el('button','第 '+line+' 行 · '+text.slice(0,60))
      go.onclick=()=>locate(line)
      evidence.append(go)
      if(++found>=12) break
    }
    if(!found) evidence.append(el('small','暂无匹配原文'))
  }
  card.append(evidence)
  const versions=el('div','')
  versions.className='bind'
  const looks=selectField('造型版本',r.looks.map((l,i)=>[l.id,'V'+(i+1)+' · '+l.label]),v.id)
  looks.onchange=()=>pickRole(r,r.looks.find(l=>l.id===looks.value))
  versions.append(looks,button('＋ 复制造型',()=>{
    if(r.looks.length>=200) return note('造型已达上限')
    const copy={...v,id:newId(),label:'造型 '+(r.looks.length+1)}
    r.looks.push(copy);change();pickRole(r,copy)
    note('已复制。修改后请在下方指定使用该造型的镜头。')
  }))
  card.append(versions)
  for(const [key,title] of Object.entries({label:'造型名称',face:'外貌',outfit:'服装',voice:'声线'})) {
    card.append(textField(title,v,key))
  }
  const assets=el('div','')
  assets.className='assets'
  assets.append(mediaField(r,v,'image','参考图'),mediaField(r,v,'sound','声音样本'))
  card.append(assets,el('small','每份 ≤ 12 MB · 仅存本机 · 权限记录不会触发外发'))
  if(episodes.length) bindings(card,r,v)
  const actions=el('div','')
  actions.className='bind'
  if(cast.length>1) {
    const source=selectField('合入角色',cast.filter(x=>x!==r).map(x=>[x.id,shortName(x)]))
    actions.append(source,button('合入当前角色',()=>{
      const from=cast.find(x=>x.id===source.value)
      if(!confirm('把 '+shortName(from)+' 合入 '+shortName(r)+'？同镜保留当前造型。')) return
      const conflicts=mergeInto(cast,r,from)
      change();showCast();note('已合并，重叠镜头 '+conflicts+' 处。原造型均保留。')
    }))
  }
  actions.append(button('移除角色',()=>{
    if(!confirm('从本季移除该角色及其出场记录？已保存版本仍可恢复。')) return
    cast=cast.filter(x=>x!==r)
    change();pickRole(cast[0])
  }))
  card.append(actions)
}
act(()=>openSeason())
