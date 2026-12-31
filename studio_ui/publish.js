function deliveryRequest(mode,extra={}){
  if(dirty||!current.id) throw Error('请先保存项目')
  return api('youtube',{mode,id:current.id,rev:current.rev,...extra})
}
$('deliveryMode').onchange=()=>{
  $('deliveryTime').hidden=$('deliveryMode').value!=='schedule'
  $('deliveryOptions').hidden=$('deliveryMode').value==='export'
}
$('deliver').onclick=()=>act(async()=>{
  const report=$('deliveryReport')
  const mode=$('deliveryMode').value
  const {rows}=await deliveryRequest('export')
  report.textContent=rows.map(r=>r.title).join('\n')
  if(mode==='export'){
    const a=el('a','下载交付清单')
    a.href=URL.createObjectURL(new Blob([JSON.stringify(rows,null,2)],{type:'application/json'}))
    a.download='season-'+current.id+'.json'
    report.append('\n',a)
    a.click()
    return
  }
  const when=new Date($('deliveryTime').value)
  if(mode==='schedule'&&!(when>Date.now())) throw Error('请选择未来时间')
  const time=mode==='schedule'?when.toISOString():null
  const kids=$('deliveryKids').value
  if(!kids) throw Error('请选择观众类型')
  const channel=await deliveryRequest('connect')
  const label=time?'统一公开 '+when.toLocaleString()+' '+Intl.DateTimeFormat().resolvedOptions().timeZone:'仅私享上传'
  if(!confirm([channel.name+' · '+channel.id,label,rows.length+' 集 · 标记 AI 合成内容',
    ...rows.map(r=>r.title),'确认授权本次整季交付？'].join('\n'))) return
  report.textContent='正在交付，请保持页面打开…'
  try{
    const data=await deliveryRequest(mode,{rows,channel:channel.id,time,kids:kids==='yes',
      approved:true,description:$('deliveryDescription').value})
    report.textContent=data.receipts.map(r=>r.title+' · '+r.state+' · https://youtu.be/'+r.video).join('\n')
  }catch(e){report.textContent=e.message;throw e}
})
