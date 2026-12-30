const assert=require('node:assert/strict')
const {scenes,evaluate,extract}=require('./studio_ui/continuity')
const eps=Array.from({length:35},(_,i)=>({id:String(i+1)}))
const lines={
  1:'观众得知密信。', 3:'林夏拿到钥匙。',4:'林夏把钥匙交给陆沉。',5:'林夏拿着钥匙。',
  6:'林夏和陆沉结婚。',7:'陆沉和林夏离婚。',8:'林夏与陆沉是夫妻。',
  9:'伏笔：旧怀表。',10:'回收伏笔：旧怀表。',
  12:'林夏左手受伤。',15:'林夏左手毫发无伤。',16:'【闪回】林夏左手无伤。',
  19:'林夏左手康复。',20:'林夏已经知道密信。',21:'林夏左手无伤。',
  22:'观众已经知道密信。',35:'林夏才知道密信。'
}
const draft={items:eps.map(({id})=>({shots:[{line:+id,text:lines[id]||'雨一直下。'}]}))}
const build=(manual=[],cast=[])=>scenes(eps,draft,cast,manual)
const {rows}=build()
const {issues,snapshot}=evaluate(rows)
assert.deepEqual(issues.map(x=>[x.row.number,x.prior.number]),[[5,4],[8,7],[15,12],[20,35]])
assert.equal(rows[15].time,null)
const find=(ep,key)=>snapshot(rows[ep-1]).find(s=>s.key.startsWith(key))
assert.equal(find(15,'伤势').after.value,'受伤')
assert.equal(find(19,'伤势').before.value,'受伤')
assert.equal(find(19,'伤势').after.value,'健康')
assert.equal(find(20,'角色知情'),undefined)
assert.equal(find(20,'观众知情').after.value,'已知')
assert.equal(find(35,'角色知情').after.value,'已知')
assert.equal(find(11,'伏笔').after.value,'回收')
const note=(n,time,events)=>({ep:String(n),shot:1,time,source:lines[n],events:events||rows[n-1].events})
const edited=build([note(15,12),note(16,12),note(12,0,[])])
assert.equal(edited.rows[11].locked,true)
assert.deepEqual(evaluate(edited.rows).issues.map(x=>x.row.number),[5,8,20])
assert.deepEqual(evaluate(build([note(16,12)]).rows).issues.map(x=>x.row.number),[5,8,15,20])
assert.ok(evaluate(build([note(16,17)]).rows).issues.some(x=>x.row.number===16))
const stale=build([{...note(12,0,[]),source:'已改写'}])
assert.equal(stale.orphans.length,1)
assert.equal(stale.rows[11].locked,false)
assert.equal(evaluate(build([note(35,2)]).rows).issues.some(x=>x.row.number===20),false)
const aliases=[{name:'林夏',id:'abcdefgh',aliases:'Lily',refs:[]}]
const english=build([note(15,0,[{kind:'伤势',key:'Lily/左手',op:'check',value:'健康'}])],aliases)
assert.ok(evaluate(english.rows).issues.some(x=>x.row.number===15))
const open=build([note(10,0,[])])
assert.ok(evaluate(open.rows).issues.some(x=>x.row.number===9))
assert.deepEqual(extract("Lily's left hand is injured."),extract('Lily左手受伤。'))
assert.deepEqual(extract('The audience learns about the letter.')[0],
  {kind:'观众知情',key:'the letter',value:'已知',op:'set'})
assert.equal(extract('Lily knows about the letter.')[0].op,'check')
assert.equal(extract('Lily gives the key to John.')[0].value,'John')
assert.equal(extract('John holds a key.')[0].op,'check')
const twins=build([], [...aliases,{...aliases[0],id:'ijklmnop'}])
assert.ok(evaluate(twins.rows).issues.some(x=>x.reason.includes('同名')))
console.log('35-episode continuity checks passed')
