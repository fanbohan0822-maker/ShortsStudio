const newId = () => crypto.randomUUID().replaceAll('-','')
function makeLook(info={},label='初始造型') {
  return {id:newId(), label, face:info.face||'', outfit:info.outfit||'', voice:info.voice||'',
    image:'', sound:'', imageScope:'none', soundScope:'none'}
}
function makeRole(info={}) {
  return {id:newId(), name:info.name||'新角色', aliases:(info.aliases||[]).join('、'),
    looks:[makeLook(info)],refs:[]}
}
function namesOf(r) {
  return [...new Set([r.name,...r.aliases.split(/[、,，;；\n]/)].map(x=>x.trim()).filter(Boolean))]
}
function mentions(text,name) {
  if(/^[a-zA-Z]+$/.test(name)) return new RegExp('\\b'+name+'\\b','i').test(text)
  return text.includes(name)
}
function assign(role, episode, shot, look, auto=false) {
  const ref=role.refs.find(x=>x.episode===episode && x.shot===shot)
  if(!ref) role.refs.push({episode,shot,look,dirty:!auto})
  else if(!auto && ref.look!==look) Object.assign(ref,{look,dirty:true})
}
function editLook(role,look,key,value) {
  if(look[key]===value) return
  look[key]=value
  if(key==='label') return
  for(const r of role.refs) if(r.look===look.id) r.dirty=true
}
function mergeInto(roles,target,source) {
  if(target===source) throw Error('请选择不同的角色')
  const aliases=[...new Set([...namesOf(target),...namesOf(source)])].filter(x=>x!==target.name).join('、')
  if(aliases.length>500||target.looks.length+source.looks.length>200) throw Error('合并后超出角色容量')
  target.aliases=aliases
  target.looks.push(...source.looks)
  let conflicts=0
  for(const ref of source.refs) {
    const prior=target.refs.find(r=>r.episode===ref.episode&&r.shot===ref.shot)
    if(prior) {prior.dirty=true; conflicts++}
    else target.refs.push({...ref,dirty:true})
  }
  roles.splice(roles.indexOf(source),1)
  return conflicts
}
function splitRole(role,selected) {
  const other=makeRole({name:role.name})
  other.aliases=role.aliases
  const versions=new Map()
  other.looks=role.looks.map(v=>{
    const id=newId()
    versions.set(v.id,id)
    return {...v,id,imageScope:'none',soundScope:'none'}
  })
  other.refs=role.refs.filter(r=>selected.has(r)).map(r=>({...r,look:versions.get(r.look),dirty:true}))
  role.refs=role.refs.filter(r=>!selected.has(r))
  return other
}
// Re-index identical spans, mark merged or split spans for review.
function reconcileShots(roles,episode,oldItem,nextItem) {
  const old=oldItem.shots, next=nextItem.shots
  if(old.length===next.length && old.every((s,i)=>s.text===next[i].text)) return false
  for(const r of roles) {
    const refs=r.refs.filter(x=>x.episode===episode)
    r.refs=r.refs.filter(x=>x.episode!==episode)
    for(const ref of refs) {
      const src=old[ref.shot-1]
      if(!src) continue
      next.forEach((s,i)=>{
        if(s.start-nextItem.start>=src.end-oldItem.start || s.end-nextItem.start<=src.start-oldItem.start) return
        const prior=r.refs.find(x=>x.episode===episode&&x.shot===i+1)
        if(prior) prior.dirty=true
        else r.refs.push({...ref,shot:i+1,dirty:ref.dirty||s.text!==src.text})
      })
    }
  }
  return true
}
function pruneCast(roles,eps,planData) {
  const ids=new Map(eps.map((e,i)=>[e.id,planData?.items[i]?.shots.length||0]))
  let dropped=0
  for(const role of roles) {
    const size=role.refs.length
    role.refs=role.refs.filter(ref=>ids.has(ref.episode)&&ref.shot<=ids.get(ref.episode))
    dropped+=size-role.refs.length
  }
  return dropped
}
function scanRoles(roles, candidates, eps, planData, onlyEpisodes=null) {
  // Resolve explicit bilingual pairs before single-language mentions.
  for(const person of [...candidates].sort((a,b)=>(b.aliases?.length||0)-(a.aliases?.length||0))) {
    if(roles.length>=500) break
    if(!roles.some(r=>namesOf(r).includes(person.name))) roles.push(makeRole(person))
  }
  if(!planData) return
  const owners=new Map()
  for(const role of roles) for(const word of namesOf(role)) {
    const key=word.toLowerCase()
    owners.set(key,owners.has(key)&&owners.get(key)!==role?null:role)
  }
  const known=new Map(roles.map(r=>[r,new Set(r.refs.map(x=>x.episode+'-'+x.shot))]))
  planData.items.forEach((item,i)=>{
    const episode=eps[i].id
    if(onlyEpisodes&&!onlyEpisodes.has(episode)) return
    item.shots.forEach((s,j)=>{
      const id=episode+'-'+(j+1)
      const text=s.text.toLowerCase()
      for(const [word,role] of owners) {
        if(!role||known.get(role).has(id)||!text.includes(word)||!mentions(text,word)) continue
        role.refs.push({episode,shot:j+1,look:role.looks[0].id,dirty:role.looks.length>1})
        known.get(role).add(id)
      }
    })
  })
}
if(typeof module!=='undefined') module.exports={makeRole,makeLook,assign,editLook,mergeInto,splitRole,pruneCast,scanRoles,reconcileShots}
