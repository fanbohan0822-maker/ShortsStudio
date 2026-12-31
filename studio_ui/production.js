const productionEpisode=$('productionEpisode')
function refreshProduction(){
  productionEpisode.replaceChildren(...episodes.map((ep,i)=>new Option('第 '+(i+1)+' 集 · '+ep.title,ep.id)))
  $('productionReport').textContent=''
}
async function production(action){
  if(dirty||!current.id) throw Error('请先保存当前季和模型配置')
  const fields={id:current.id,rev:current.rev,episode:productionEpisode.value,stage:$('productionStage').value}
  const call=(a,extra={})=>api('production',{...fields,action:a,...extra})
  const report=$('productionReport')
  if(action==='submit'){
    const {record,keys}=await call('preview')
    if(!record.price||record.submitted) throw Error('请先获取本批报价，已提交的任务可查询结果')
    if(!confirm('授权本批 '+keys.length+' 个节点生成？即梦报价 '+record.total+' 积分，报价时余额 '+record.balance+' 积分。')) return
    await call(action,{price:record.price})
    report.textContent='已提交，可查询并下载结果。'
    return true
  }
  const {keys,record}=await call(action)
  if(record.reused){report.textContent="已复用现有素材 · 新增 0 积分";return}
  report.textContent=[keys.length+' 个节点',record.total==null?'待询价':'报价 '+record.total+' 积分 / 余额 '+record.balance+' 积分',
    record.submitted?'已记录提交':'',record.directory?'已取回 '+record.files.length+' 项 · '+record.directory:'',keys.join('、')].filter(Boolean).join('\n')
}
for(const b of document.querySelectorAll('[data-production]')) b.onclick=()=>act(()=>production(b.dataset.production))
productionEpisode.onchange=$('productionStage').onchange=()=>{$('productionReport').textContent=''}


$('finishEpisode').onclick=()=>act(async()=>{
  if(dirty||!current.id) throw Error('请先保存当前季')
  const report=$('productionReport')
  report.textContent='正在合成配音、字幕和竖屏视频…'
  try {
    const result=await api('finishEpisode',{id:current.id,rev:current.rev,episode:productionEpisode.value,
      language:$('finishLanguage').value})
    report.textContent='已导出 '+(result.frames/30).toFixed(2)+' 秒成片\n'+result.movie+'\n'+result.subtitles
  } catch(error){report.textContent=error.message;throw error}
})
