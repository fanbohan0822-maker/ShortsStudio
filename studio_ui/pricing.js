let prices, quoteShown=false
const priceKinds={
  video:['视频 A','秒','逐镜头计费'],
  alternative:['视频 B','秒','对比方案，仅替换视频报价'],
  text:['文字分析','字','整份原文按一次调用估算，含空格和换行'],
  look:['角色定稿','张','即梦按每集出场造型和逐镜场景图计费'],
  voice:['配音','秒','按每集完整时长估算一次'],
  other:['其他','次','整季一次，重试预留也计入此项']
}
function invalidateQuote() {
  if(quoteShown) {
    $('bill').replaceChildren()
    $('priceNote').textContent='方案已修改，旧报价已失效。请重新估算。'
    quoteShown=false
  }
}
function amount(x) {
  if(x==null) return '未知'
  return x.includes('.')?x.replace(/0+$/,'').replace(/\.$/,''):x
}
function priceField(label,record,key,type='text') {
  const wrap=el('label',label)
  let box
  if(Array.isArray(type)) box=selectField(label,type,record[key])
  else {
    box=el('input','')
    box.type=type
    box.maxLength=100
    if(type==='number') {
      box.min='0';box.step='any'
      box.placeholder='未填写'
    }
    box.value=record[key]??''
  }
  box.oninput=()=>{
    if(record.reference && ['provider','model','currency','resolution'].includes(key)) {
      record.price=''
      wrap.parentNode.querySelector('input[data-field="price"]').value=''
    }
    record[key]=box.value
    if(['provider','currency'].includes(key)) drawLimits()
  }
  box.dataset.field=key
  wrap.append(box)
  return wrap
}
function bucket(r) {
  return r.currency==='积分'?(r.provider.trim()||'未指定供应商')+' · 积分':r.currency
}
function drawLimits() {
  const wallets=new Set(Object.values(prices.rates).filter(r=>r.enabled).map(bucket))
  $('limits').replaceChildren(priceField('重试预留 %',prices,'retry','number'))
  for(const unit of wallets) $('limits').append(priceField('预算 · '+unit,prices.limits,unit,'number'))
}
function loadPricing(config) {
  quoteShown=false
  $('bill').replaceChildren()
  $('priceNote').textContent='仅估算，不调用模型、不扣费。填写后可随本季保存版本。'
  prices={rates:{},limits:{...config?.limits},retry:config?.retry??'30'}
  $('rates').replaceChildren()
  for(const [key,[label,unit,explain]] of Object.entries(priceKinds)) {
    const video=['video','alternative'].includes(key)
    const r=prices.rates[key]={enabled:key==='video',provider:'',model:'',resolution:video?'720p':'',
      currency:'积分',price:'',step:video?'5':key==='text'?'1000':'1',min:'0',
      round:'ceil',date:'',...config?.rates?.[key]}
    if(!config?.rates?.[key] && (key==='video'||key==='look')){
      r.provider='即梦'
      r.enabled=true
      r.model=video?'Seedance_2.0_mini':'seedream_5.0_flash'
      r.resolution=video?'720p':'2K'
      r.step='1'
      r.min=video?'4':'1'
    }
    const block=el('div','')
    block.className='rate'
    const heading=el('label','')
    const toggle=el('input','')
    toggle.type='checkbox'; toggle.checked=r.enabled
    toggle.disabled=key==='video'
    heading.append(toggle,' '+label)
    const grid=el('div','')
    grid.className='priceGrid'
    grid.hidden=!r.enabled
    toggle.oninput=()=>{r.enabled=toggle.checked;grid.hidden=!r.enabled;drawLimits()}
    block.append(heading,el('small',explain+(r.reference?' · 即梦参考方案，生效日默认取查询日，请核实价格和进位规则':'')),grid)
    const add=(text,prop,type)=>grid.append(priceField(label+' · '+text,r,prop,type))
    add('供应商','provider')
    add('模型或项目','model')
    if(video||key==='look') add('分辨率','resolution')
    add('币种','currency',[['积分','积分'],['CNY','人民币 CNY'],['USD','美元 USD']])
    add('单价','price','number')
    add('每单位'+unit,'step','number')
    add('最低'+unit,'min','number')
    add('进位','round',[['ceil','逐次向上取整'],['exact','按用量比例']])
    add('生效日','date','date')
    $('rates').append(block)
  }
  drawLimits()
}
function printReport(name,report) {
  const block=el('div','')
  block.className='report'
  const r=prices.rates[{A:'video',B:'alternative','文字':'text'}[name]]
  block.append(el('strong','方案 '+name+' · '+r.model+' '+r.resolution+' · '+report.status))
  if([r,prices.rates.look].some(x=>x.enabled&&x.reference)) block.append(el('p','含即梦参考方案，非正式报价'))
  for(const issue of report.issues) block.append(el('p',issue))
  for(const [unit,t] of Object.entries(report.totals)) {
    const card=el('div','')
    card.className='money'
    card.append(el('b',unit+'　'+amount(t.total)),el('small','含预留合计'))
    card.append(el('div','已知基础费 '+amount(t.base)+'　重试预留 '+amount(t.reserve)+
      '　已抵扣复用 '+amount(t.saved)))
    card.append(el('div','预算 '+amount(t.limit)+'　预算余额 '+amount(t.gap)))
    block.append(card)
  }
  const list=el('details','')
  list.append(el('summary','查看逐集与逐镜费用 · 不含预留'))
  const grouped=new Map()
  for(const row of report.details) {
    if(!grouped.has(row.ep)) grouped.set(row.ep,[])
    grouped.get(row.ep).push(row)
  }
  for(const [ep,costs] of Object.entries(report.episodes)) {
    const group=el('details','')
    const totals=Object.entries(costs).map(([u,v])=>amount(v)+' '+u).join(' / ')
    group.append(el('summary',(+ep?'第 '+ep+' 集':'全季公共费用')+' · '+totals))
    group.ontoggle=()=>{
      if(!group.open||group.childElementCount>1) return
      for(const row of grouped.get(+ep)) {
        const label=(row.shot?'镜 '+row.shot+' · ':'')+row.label+' · '+row.units
        group.append(el('div',label+'　'+amount(row.fee)+' '+row.wallet+
          (row.reuse?'　复用 '+row.reuse+' 次，节省 '+amount(row.saved):'')))
      }
    }
    list.append(group)
  }
  block.append(list)
  $('bill').append(block)
}
function estimateNow(textOnly) {return act(async()=>{
  $('bill').replaceChildren()
  quoteShown=false
  if(!textOnly&&(stale||memoryEdit)) {
    $('priceNote').textContent='请先完成拆集或锁定事件，再估算。'
    return
  }
  try {
    const {rows,orphans}=textOnly?{rows:[],orphans:[]}:Continuity.scenes(episodes,draft,cast,memory)
    const continuity=orphans.length+Continuity.evaluate(rows).issues.length+rows.filter(x=>x.time===null).length
    const result=await api('quote',{textOnly,continuity,story:$('story').value,brief:$('brief').value,
      rules:draft?.rules??null,cast,memory,episodes,pricing:prices})
    $('priceNote').textContent='试算日期 '+Object.values(result.plans)[0].date+' · '+result.revision.slice(0,10)+
      ' · 仅估算勾选项。未授权提交，未扣费。'
    for(const [name,report] of Object.entries(result.plans)) printReport(name,report)
    quoteShown=true
  } catch(e) {$('priceNote').textContent=e.message}
})}
$('estimate').onclick=()=>estimateNow(false)
$('estimateText').onclick=()=>estimateNow(true)
act(()=>openSeason())
