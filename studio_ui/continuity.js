// State transitions are replayed from the current draft. Checks never establish a fact.
const Continuity = (()=>{
  const kinds=['伤势','道具','关系','角色知情','观众知情','伏笔']
  const tips={
    伤势:'核对受伤、康复时间或闪回位置。',
    道具:'补充交接过程，或核对持有人。',
    关系:'检查关系变化发生在哪一场。',
    角色知情:'推迟使用该信息，或补入该角色得知秘密的场景。',
    观众知情:'核对首次向观众揭晓的集数。',
    伏笔:'检查埋设与回收的播出顺序。'
  }
  function extract(text) {
    const events=[]
    function add(kind,key,value,op='set') {
      key=key?.trim();value=value?.trim()
      if(key&&value) events.push({kind,key,value,op})
    }
    // Use short, explicit clauses. No inference from unmentioned characters.
    const person='([\\u4e00-\\u9fff]{1,4}?|[A-Za-z]{1,30})'
    const injury=new RegExp('^'+person+'(?:的)?(左手|右手|左腿|右腿|手臂|手|腿|肩膀)?(?:已经|仍然|依然|仍|已)?(受伤了?|负伤|康复了?|痊愈了?|伤愈|毫发无伤|完好无损|没有受伤|未受伤|无伤|带伤|有伤)$')
    const secret=new RegExp('^'+person+'(终于得知|才得知|得知|发现了|才知道|获悉|已经知道|早已知道|早就知道|已知道|知道|不知道|尚不知|并不知道)[：:「“]?(.{1,80})$')
    const prop=new RegExp('^'+person+'(拿到|捡起|接过|拿着|持有|握着|保管着)(.{1,40})$')
    const relation=new RegExp('^'+person+'(?:与|和)'+person+'(结婚|离婚|分手|结盟|决裂|是夫妻|是盟友|是敌人)了?$')
    for(let clause of text.split(/[，。！？；,\n;!?.]+/)) {
      clause=clause.trim().replace(/^(?:【?闪回[^】]*】|闪回[：:]|回忆[：:]|随后|此时|突然|flashback:)\s*/i,'').replace(/[」”]$/,'')
      const english=clause.match(/^([A-Za-z]+)(?:'s (left hand|right hand|left leg|right leg))? (is injured|was injured|is unhurt|is unharmed|has recovered|recovers|is healed|is still injured)$/i)
      if(english) {
        const limb=({'left hand':'左手','right hand':'右手','left leg':'左腿','right leg':'右腿'})[english[2]?.toLowerCase()]
        add('伤势',english[1]+(limb?'/'+limb:''),/injured/i.test(english[3])?'受伤':'健康',
            /unhurt|unharmed|still/i.test(english[3])?'check':'set')
      }
      const knows=clause.match(/^(?:the )?([A-Za-z]+) (learns|discovers|already knows|knows|does not know|finds out) (?:that |about )?(.{1,90})$/i)
      if(knows) {
        const audience=/^audience$/i.test(knows[1])
        add(audience?'观众知情':'角色知情',(audience?'':knows[1]+'/')+knows[3].toLowerCase(),
            /not/i.test(knows[2])?'未知':'已知',/know/i.test(knows[2])?'check':'set')
      }
      const holds=clause.match(/^([A-Za-z]+) (picks up|holds|takes|carries) (?:the |a )?(.{1,50})$/i)
      if(holds) add('道具',holds[3].toLowerCase(),holds[1],/holds|carries/i.test(holds[2])?'check':'set')
      const gives=clause.match(/^[A-Za-z]+ (?:hands|gives) (?:the |a )?(.{1,50}) to ([A-Za-z]+)$/i)
      if(gives) add('道具',gives[1].toLowerCase(),gives[2])
      let m=clause.match(injury)
      if(m) {
        const check=/无伤|完好|没有受伤|未受伤|带伤|有伤/.test(m[3])
        add('伤势',m[1]+(m[2]?'/'+m[2]:''),/^(受伤|负伤|带伤|有伤)/.test(m[3])?'受伤':'健康',check?'check':'set')
      }
      m=clause.match(secret)
      if(m) {
        const check=/^(已经知道|早已知道|早就知道|已知道|知道|不知道|尚不知|并不知道)$/.test(m[2])
        add(m[1]==='观众'?'观众知情':'角色知情',(m[1]==='观众'?'':m[1]+'/')+m[3],
          m[2].includes('不')?'未知':'已知',check?'check':'set')
      }
      m=clause.match(prop)
      if(m) add('道具',m[3].replace(/^(?:了|这把|那把|一把)/,''),m[1],/拿着|持有|握着|保管着/.test(m[2])?'check':'set')
      m=clause.match(/^.{1,6}?(?:把|将)(.{1,40}?)(?:交给|递给|转交给)了?([\u4e00-\u9fff]{1,4}|[A-Za-z]+)$/)
      if(m) add('道具',m[1],m[2])
      m=clause.match(relation)
      if(m) add('关系',[m[1],m[2]].sort().join('/'),({结婚:'夫妻',结盟:'盟友',决裂:'敌人'})[m[3]]||m[3].replace(/^是/,''),m[3].startsWith('是')?'check':'set')
      m=clause.match(/^(埋下伏笔|伏笔|回收伏笔|回收)[：:](.{1,80})$/)
      if(m) add('伏笔',m[2],m[1].startsWith('回收')?'回收':'埋下')
    }
    return events
  }

  function scenes(episodes,draft,cast,manual) {
    const names=new Map()
    for(const r of cast) {
      for(const name of new Set([r.name,...r.aliases.split(/[、,，;；\n]/)].map(n=>n.trim().toLowerCase()).filter(Boolean))) {
        if(!names.has(name)) names.set(name,[])
        names.get(name).push(r)
      }
    }
    const edits=new Map(manual.map(x=>[x.ep+':'+x.shot,x]))
    const used=new Set(), rows=[]
    episodes.forEach((ep,i)=>{
      const shots=draft?.items[i].shots||[{text:'',line:0}]
      shots.forEach((s,j)=>{
        const shot=draft?j+1:0
        const edit=edits.get(ep.id+':'+shot)
        const locked=edit && edit.source===s.text
        if(locked) used.add(edit)
        const events=locked?edit.events:extract(s.text)
        const time=locked?edit.time:/闪回|回忆[：:]|flashback/i.test(s.text)?null:0
        const row={ep:ep.id,number:i+1,shot,source:s.text,line:s.line,time,locked:!!locked,
          order:rows.length,events,label:'E'+String(i+1).padStart(3,'0')+(shot?' 镜'+shot:' 整集')}
        function identity(name) {
          const options=names.get(name.toLowerCase())||[]
          if(!options.length) return name
          const hits=options.length===1?options:options.filter(r=>r.refs.some(x=>x.episode===ep.id&&x.shot===shot))
          if(hits.length!==1) { row.ambiguous=true; return name }
          const actor=hits[0]
          return actor.name+((names.get(actor.name.toLowerCase())?.length||0)>1?'#'+actor.id.slice(0,8):'')
        }
        row.facts=events.map(e=>{
          row.ambiguous=false
          let {key,value}=e
          const parts=key.split('/')
          if(e.kind==='伤势'||e.kind==='角色知情') parts[0]=identity(parts[0])
          if(e.kind==='关系') key=parts.map(identity).sort().join('/')
          else key=parts.join('/')
          if(e.kind==='道具') value=identity(value)
          return {...e,key,value,ambiguous:row.ambiguous}
        })
        rows.push(row)
      })
    })
    return {rows,orphans:manual.filter(x=>!used.has(x))}
  }

  function evaluate(rows) {
    const issues=[], history=new Map()
    const rank=row=>row.time===null?null:row.time||row.number
    const ordered=rows.slice().sort((a,b)=>rank(a)-rank(b)||
      Number(!a.time)-Number(!b.time)||a.order-b.order)
    const ordinal=new Map(ordered.map((r,i)=>[r,i]))
    function warn(row,event,reason,prior=null) {
      issues.push({row,event,reason,prior,tip:tips[event.kind]})
    }
    const audience=e=>e.kind==='观众知情'||e.kind==='伏笔'
    for(const publicView of [false,true]) {
      const state=new Map(), early=new Map()
      for(const row of publicView?rows:ordered) {
        for(const e of row.facts) {
          if(audience(e)!==publicView) continue
          if(e.ambiguous) {warn(row,e,'同名角色未区分，请先指定镜头出场');continue}
          if(!publicView&&rank(row)===null) continue
          const id=e.kind+' · '+e.key
          const before=state.get(id)
          if(e.op==='check') {
            if(before&&before.value!==e.value) warn(row,e,'此前为「'+before.value+'」，此处为「'+e.value+'」',before.row)
            if(!before&&e.kind.endsWith('知情')&&e.value==='已知') {
              if(!early.has(id)) early.set(id,[])
              early.get(id).push({row,e})
            }
            continue
          }
          if(early.has(id)&&e.value==='已知') {
            for(const pending of early.get(id)) warn(pending.row,pending.e,'提前知情，后续才首次揭晓',row)
            early.delete(id)
          }
          if(e.kind==='伏笔'&&e.value==='回收'&&before?.value!=='埋下') warn(row,e,'回收前未发现对应伏笔',before?.row)
          const entry={row,value:e.value,at:publicView?row.order:ordinal.get(row),publicView}
          state.set(id,entry)
          if(!history.has(id)) history.set(id,[])
          history.get(id).push(entry)
        }
      }
      for(const pending of early.values()) for(const {row,e} of pending) warn(row,e,'未找到知情来源，请核对')
      if(publicView) for(const entry of state.values()) {
        if(entry.value==='埋下') warn(entry.row,entry.row.facts.find(e=>e.kind==='伏笔'&&state.get(e.kind+' · '+e.key)===entry),'季末仍未回收，可保留至下季')
      }
    }
    function snapshot(row) {
      const states=[]
      for(const [key,entries] of history) {
        const broadcast=entries[0].publicView
        if(!broadcast&&row.time===null) continue
        const at=broadcast?row.order:ordinal.get(row)
        const before=entries.findLast(x=>x.at<at)
        const after=entries.findLast(x=>x.at<=at)
        if(after) states.push({key,before,after})
      }
      return states
    }
    return {issues:issues.sort((a,b)=>a.row.order-b.row.order),snapshot}
  }
  return {kinds,extract,scenes,evaluate}
})()
if(typeof module!=='undefined') module.exports=Continuity
