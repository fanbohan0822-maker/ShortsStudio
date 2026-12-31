// Model discovery stays independent of project data and never sends the story.
function rateFromModel(info,resolution,useHint) {
  const h=info.hint, video=info.kind==='video'
  const usable=h && h.resolution===resolution && h.billedUnit===(video?'second':'image')
  return {enabled:true,provider:'即梦',model:info.key,resolution,currency:'积分',
    price:useHint&&usable?String(h.credits):'',step:useHint&&usable?String(h.billedAmount):'1',
    min:String(info.duration.min||0),round:'exact',reference:!!(useHint&&usable),
    date:useHint&&usable?new Date().toLocaleDateString('sv-SE'):''}
}

function checkShots(info,items) {
  const {min,max,step}=info.duration
  if(info.kind!=='video'||!items?.length||!min||!max) return ''
  const conflicts=[]
  items.forEach((item,i)=>item.shots.forEach((s,j)=>{
    const seconds=s.frames/30
    if(seconds<min||seconds>max||(step&&(seconds-min)%step!==0))
      conflicts.push('第'+(i+1)+'集镜头'+(j+1))
  }))
  return conflicts.length?'当前有 '+conflicts.length+' 个镜头时长不匹配，包括 '+conflicts.slice(0,3).join('、'):'当前镜头时长均在范围内'
}

function showModel(info) {
  const area=$('modelInfo'), video=info.kind==='video', h=info.hint
  const d=info.duration
  area.replaceChildren(el('p',info.key+' · 比例 '+(info.ratios.join('、')||'未知')+
    (d.min&&d.max?' · '+d.min+'–'+d.max+' 秒，步长 '+(d.step||'未知')+' 秒':'')))
  if(info.ratios.length&&!info.ratios.includes('9:16')) area.append(el('p','目录未列出竖屏 9:16'))
  const resolution=el('select','')
  resolution.setAttribute('aria-label','模型分辨率')
  for(const r of info.resolutions) resolution.add(new Option(r,r))
  if(!resolution.length) resolution.add(new Option('未知分辨率',''))
  if(h&&info.resolutions.includes(h.resolution)) resolution.value=h.resolution
  const opt=el('input','')
  opt.type='checkbox'
  const label=el('label','')
  label.append(opt,' 用参考价按比例试算（实际计费待确认）')
  resolution.onchange=()=>{
    opt.checked=false
    opt.disabled=!h||resolution.value!==h.resolution||h.billedUnit!==(video?'second':'image')
  }
  resolution.onchange()
  area.append(el('p',h?'参考价 · '+h.resolution+' · '+h.billedAmount+
    (h.billedUnit==='second'?' 秒':' 张')+' / '+h.credits+' 积分':'暂无参考价，请手填单价'),resolution,label)
  const bar=el('div','')
  bar.className='bar'
  const status=el('p','')
  if(video) bar.append(button('核对当前分镜时长',()=>{
    status.textContent=checkShots(info,draft?.items)||'请先拆集并确认模型提供时长范围'
  }))
  for(const key of video?['video','alternative']:['look']) {
    bar.append(button('用于'+priceKinds[key][0],()=>{
      prices.rates[key]=rateFromModel(info,resolution.value,opt.checked)
      loadPricing(prices)
      change()
      status.textContent='已更新'+priceKinds[key][0]+'，请核对下方费率并重新估算。'
    }))
  }
  area.append(bar,status)
}

if(typeof document!=='undefined') {
  const note=$('providerNote'),box=$('modelChoice')
  $('refreshModels').onclick=async()=>{
    $('refreshModels').disabled=true
    box.replaceChildren()
    $('modelInfo').replaceChildren()
    note.textContent='正在读取本机即梦登录状态和目录…'
    try {
      const data=await api('catalog',{provider:'jimeng'})
      if(!data.connected) {
        note.textContent='即梦未登录。请在本机终端执行 jimeng-novel login，授权后重新检测。'
        return
      }
      note.textContent='已登录 · '+data.models.length+' 个模型 · 余额 '+(data.balance??'未知')+
        ' 积分。目录可见不保证有生成权限。'+data.warnings.join('，')
      if(!data.models.length) return
      const select=el('select','')
      select.setAttribute('aria-label','即梦模型')
      select.add(new Option('选择模型查看参数',''))
      for(const m of data.models) select.add(new Option((m.kind==='video'?'视频':'图片')+' · '+m.name+' · '+m.key,m.key))
      select.onchange=async()=>{
        const area=$('modelInfo')
        area.replaceChildren()
        if(!select.value) return
        select.disabled=$('refreshModels').disabled=true
        area.textContent='正在读取模型参数…'
        try {showModel(await api('describe',{provider:'jimeng',key:select.value}))}
        catch(e) {area.textContent=e.message;select.value=''}
        finally {select.disabled=$('refreshModels').disabled=false}
      }
      box.append(select)
    } catch(e) {note.textContent=e.message}
    finally {$('refreshModels').disabled=false}
  }
} else module.exports={rateFromModel,checkShots}
