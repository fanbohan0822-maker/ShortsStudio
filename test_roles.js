const assert=require('node:assert/strict')
const {makeRole,makeLook,assign,editLook,mergeInto,splitRole,pruneCast,scanRoles}=require('./studio_ui/roles.js')
const eps=Array.from({length:12},(_,i)=>({id:String(i+1)}))
const draft={items:eps.map(()=>({shots:[{text:'林夏上车。'},{text:'Lily said hello.'}]}))}
const roles=[]
scanRoles(roles,[{name:'林夏'},{name:'Lily'}],eps,draft)
const [hero,english]=roles
assert.equal(hero.refs.length,12)
assert.equal(mergeInto(roles,hero,english),0)
assert.equal(roles.length,1)
assert.equal(hero.aliases,'Lily')
assert.equal(hero.refs.length,24)
const change=makeLook({outfit:'红衣'},'雨夜')
hero.looks.push(change)
for(const x of hero.refs) x.dirty=false
assign(hero,'12',1,change.id)
assert.ok(hero.refs.filter(x=>x.episode!=='12').every(x=>!x.dirty&&x.look!==change.id))
for(const x of hero.refs) x.dirty=false
editLook(hero,change,'image','reference')
assert.deepEqual(hero.refs.filter(x=>x.dirty).map(x=>[x.episode,x.shot]),[['12',1]])
change.imageScope='approved'
const twin=splitRole(hero,new Set(hero.refs.filter(x=>x.dirty)))
assert.notEqual(twin.id,hero.id)
assert.equal(twin.name,hero.name)
assert.equal(twin.refs.length,1)
assert.equal(twin.looks.at(-1).imageScope,'none')
roles.push(twin)
scanRoles(roles,[],eps,draft)
assert.equal(hero.refs.length,23)
assert.equal(twin.refs.length,1)
assert.equal(pruneCast(roles,eps.slice(0,11),draft),2)
assert.equal(twin.refs.length,0)
assert.equal(hero.refs.length,22)
const two=[makeRole({name:'甲'}),makeRole({name:'乙'})]
for(const r of two) assign(r,'1',1,r.looks[0].id)
assert.equal(mergeInto(two,...two),1)
assert.equal(two[0].refs.length,1)
const {reconcileShots}=require('./studio_ui/roles.js')
const before={start:0,shots:[{start:0,end:2,text:'AB'}]}
const after={start:5,shots:[{start:5,end:6,text:'A'},{start:6,end:7,text:'B'}]}
assert.ok(reconcileShots(two,'1',before,after))
assert.deepEqual(two[0].refs.map(x=>x.shot),[1,2])
assert.ok(two[0].refs.every(x=>x.dirty))
const bilingual=[]
scanRoles(bilingual,[{name:'Lily'},{name:'林夏', aliases:['Lily']}],eps,draft)
assert.equal(bilingual.length,1)
assert.equal(bilingual[0].refs.length,24)
console.log('Role and version bindings passed')
