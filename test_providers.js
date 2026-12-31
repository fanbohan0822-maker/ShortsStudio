const assert=require('node:assert/strict')
const {rateFromModel,checkShots}=require('./studio_ui/providers')
const info={kind:'video',key:'v1',duration:{min:4,max:10,step:1},
  hint:{resolution:'720p',credits:10,billedAmount:5,billedUnit:'second'}}
assert.equal(rateFromModel(info,'720p',false).price,'')
assert.equal(rateFromModel(info,'1080p',true).price,'')
const r=rateFromModel(info,'720p',true)
assert.equal(r.price,'10')
assert.equal(r.step,'5')
assert.match(r.date,/^\d{4}-\d{2}-\d{2}$/)
assert.match(checkShots(info,[{shots:[90,120,135,300,330].map(frames=>({frames}))}]),/有 3 个/)
console.log('模型费率与时长检查通过')
