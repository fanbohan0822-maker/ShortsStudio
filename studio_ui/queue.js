let queueTimer=0, queueEpoch=0
function resetQueue(){
  clearTimeout(queueTimer)
  queueEpoch++
  $('queueStatus').replaceChildren()
  if(current.id) queueRequest('status').catch(e=>{$('queueStatus').textContent=e.message})
}
async function queueRequest(action){
  const token=queueEpoch,id=current.id
  if(!id || (action==='start' && dirty)) throw Error('请先保存项目版本')
  const data=await api('seasonQueue',{id,rev:current.rev,action,language:$('finishLanguage').value})
  if(token!==queueEpoch || current.id!==id) return
  clearTimeout(queueTimer)
  const area=$('queueStatus')
  area.replaceChildren()
  if(!data.rows) return
  const rows=Object.entries(data.rows)
  const passed=rows.filter(([,r])=>r.status==='通过质检').length
  area.append(el('p','版本 '+data.rev+' · '+(data.running?'运行中':data.message)+' · 已通过 '+passed+' 集'))
  const waiting=rows.filter(([,r])=>r.status==='待授权')
  if(waiting.length){
    const cost=waiting.reduce((sum,[,r])=>sum+r.total,0)
    area.append(el('p','当前待授权 '+waiting.length+' 批 · 合计 '+cost+' 积分'))
  }
  for(const [eid,r] of rows){
    const line=el('p','第 '+r.number+' 集 · '+r.status+(r.error?' · '+r.error:''))
    if(r.status==='待授权' && current.rev===data.rev){
      line.append(' · '+(r.stage==='assets'?'参考图':'镜头视频')+' · '+r.total+' 积分 ')
      line.append(button('核对并授权',async()=>{
        if(dirty) throw Error('请先保存项目')
        $('productionEpisode').value=eid
        $('productionStage').value=r.stage
        if(await production('submit')) await queueRequest('start')
      }))
    }
    if(r.output) line.append(' · '+r.output.movie)
    area.append(line)
  }
  if(data.running) queueTimer=setTimeout(()=>queueRequest('status').catch(e=>{area.textContent=e.message}),2500)
}
$('queueStart').onclick=()=>act(()=>queueRequest('start'))
$('queuePause').onclick=()=>act(()=>queueRequest('pause'))
