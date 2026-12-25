import {randomInt} from 'node:crypto'
export function check(ok,msg='参数有误'){if(!ok)throw Error(msg)}
export const int=(v,n,m)=>Number.isInteger(v)&&v>=n&&v<=m
export {rulebooks,rulebookList,systems} from './play/rulebooks.mjs'
export const presets=[
 {name:'越过门槛',bag:[4,6,6,8,10,12,20],mode:'sum',target:14},
 {name:'成功数',bag:Array(8).fill(6),mode:'count',threshold:5,target:3},
 {name:'取最高',bag:[6,8,10,12],mode:'max',target:6}
]
export const modes={
 sum:({values})=>values.reduce((a,b)=>a+b),
 max:({values})=>Math.max(...values),
 count:({values,rule})=>values.filter(x=>x>=rule.threshold).length
}
export function validate(r){
 check(typeof r?.name==='string'&&r.name.trim()&&r.name.length<=32,'需要规则名称')
 check(Array.isArray(r.bag)&&int(r.bag.length,1,60)&&r.bag.every(n=>int(n,2,1000)),'骰袋需要 1–60 颗 2–1000 面骰')
 check(typeof r.mode==='string'&&Object.hasOwn(modes,r.mode),'没有安装这种判定模块')
 check(int(r.target,-100000,100000)&&(r.mode!=='count'||int(r.threshold,1,1000)),'检查目标值和成功点数')
 if(r.bags!==undefined){
 check(r.bags&&typeof r.bags==='object'&&!Array.isArray(r.bags),'bags 须按昵称设置')
 for(const bag of Object.values(r.bags))validate({...r,bags:undefined,bag})
 }
 return r
}
export function roll(rule,ids,draw=n=>randomInt(1,n+1)){
 check(Array.isArray(ids)&&ids.length&&new Set(ids).size===ids.length&&ids.every(i=>int(i,0,rule.bag.length-1)),'请从骰袋中选择不同的骰子')
 const sides=ids.map(i=>rule.bag[i]),values=sides.map(draw)
 const score=modes[rule.mode]({values,sides,rule,draw})
 check(Number.isFinite(score),'判定模块须返回分数')
 return {values,sides,score,pass:score>=rule.target,target:rule.target,rule:rule.name}
}