let scripts={}
function showScripts(){
  const area=$('scriptList')
  area.replaceChildren()
  for(const [i,ep] of episodes.entries()){
    const script=scripts[ep.id]
    if(!script) continue
    const block=el('details','')
    block.append(el('summary','第 '+(i+1)+' 集 · '+script.summary))
    for(const [j,s] of script.shots.entries()){
      block.append(el('h3','镜头 '+(j+1)),el('p',s.action),el('p',s.camera))
      if(s.dialogue) block.append(el('p','对白 · '+s.dialogue))
      if(s.narration) block.append(el('p','旁白 · '+s.narration))
      block.append(el('p','生成提示词 · '+s.prompt))
    }
    area.append(block)
  }
}
$('writeSeason').onclick=()=>act(async()=>{
  if(!draft||stale||memoryEdit) throw Error('请先完成拆集并锁定记忆修改')
  await save()
  const engine=$('writerEngine').value
  let previous=''
  for(const [i,ep] of episodes.entries()){
    const item=draft.items[i]
    const shots=item.shots.map(s=>({text:s.text,frames:s.frames,fps:30}))
    const roles=cast.filter(r=>r.refs?.some(x=>x.episode===ep.id)).map(r=>({
      name:r.name,refs:r.refs.filter(x=>x.episode===ep.id),looks:r.looks.map(({id,label,face,outfit,voice})=>({id,label,face,outfit,voice}))}))
    const prior=new Set(episodes.slice(0,i+1).map(e=>e.id))
    const context={episode:i+1,brief:$('brief').value,shots,roles,previous,
      memory:memory.filter(m=>prior.has(m.ep))}
    const hash=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify(engine==='http'?context:[engine,context])))
    const fingerprint=Array.from(new Uint8Array(hash),n=>n.toString(16).padStart(2,'0')).join('')
    if(scripts[ep.id]?.fingerprint!==fingerprint){
      $('writerNote').textContent='正在编写第 '+(i+1)+' 集'
      const script=await api('writeEpisode',{context,engine})
      scripts[ep.id]={...script,fingerprint}
      dirty=true
      await save()
    }
    previous=scripts[ep.id].summary
  }
  showScripts()
  $('writerNote').textContent='整季剧本已保存'
}).finally(()=>{if($('msg').classList.contains('error')) $('writerNote').textContent='本轮已停止，完成的集可在下次继续使用'})

