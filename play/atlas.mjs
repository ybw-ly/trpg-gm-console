import fs from 'node:fs'
import {check,int} from '../rules.mjs'
const original='dock-lock lock-shop shop-ship shop-hall hall-mess hall-bath mess-garden garden-bath hall-shaft shaft-duct duct-bath duct-mess shop-lift lift-mine mine-tunnel tunnel-deep tunnel-gap gap-ante'
export function repair(m){
 if(m?.title!=='Y-14 · 站内探索'||m.nodes?.length!==16||m.edges?.map(e=>e.join('-')).join(' ')!==original)return m
 return {...m,edges:original.replace('garden-bath','mess-bath duct-shop').split(' ').map(x=>x.split('-'))}
}
function validate(m){
 m=repair(m)
 const str=(v,n)=>typeof v==='string'&&v.trim().length&&v.length<=n
 check(str(m.title,40)&&Array.isArray(m.nodes)&&int(m.nodes.length,1,100),'需要地图名和 1–100 个节点')
 const ids=new Set()
 const nodes=m.nodes.map(({id,name,x,y})=>{
 check(str(id,36)&&!ids.has(id)&&str(name,12)&&int(x,32,608)&&int(y,28,344),'节点 ID 必须唯一，名称最多 12 字，坐标需在画布内')
 ids.add(id);return {id,name,x,y}
 })
 check(Array.isArray(m.edges)&&m.edges.length<=250&&m.edges.every(e=>Array.isArray(e)&&e.length===2&&e.every(x=>ids.has(x))&&e[0]!==e[1]),'路线必须连接两个已有节点')
 const known=[...new Set(m.known||[m.current])]
 check(known.includes(m.current)&&known.every(id=>ids.has(id)),'当前位置必须是已探索节点')
 const trail=Array.isArray(m.trail)?m.trail.slice(-300).filter(id=>ids.has(id)):[]
 if(trail.at(-1)!==m.current)trail.push(m.current)
 return {title:m.title,nodes,edges:m.edges,known,current:m.current,trail}
}
export function atlas(read,write,onChange=null){
 let state=read('node-map')||{rev:1,map:validate(JSON.parse(fs.readFileSync('play/abbey.map.json','utf8')))}
 state={...state,map:validate(state.map)}
 function view(admin){
  const {map:m,rev}=state
  if(admin)return {...m,rev}
  const known=new Set(m.known)
  const trail=m.trail.slice(m.trail.findLastIndex(id=>!known.has(id))+1)
  return {title:m.title,current:m.current,rev,trail,nodes:m.nodes.filter(n=>known.has(n.id)),edges:m.edges.filter(e=>e.every(id=>known.has(id)))}
 }
 function update(b,admin){
  check(admin,'地图由主持人管理')
  check(b.rev===state.rev,'地图已变更，请稍后再试')
  const m=structuredClone(state.map)
  if(b.action!=='import'){
   check(m.nodes.some(n=>n.id===b.id),'无此节点')
   const set=new Set(m.known)
   if(b.action==='cover'){check(b.id!==m.current,'先移走队伍，再遮蔽当前位置');set.delete(b.id)}
   else if(b.action==='reveal')set.add(b.id)
   else if(b.action==='move'){
    const via=b.route??[b.id]
    check(Array.isArray(via)&&via.length>0&&via.length<=100&&via.at(-1)===b.id,'请确认移动路线')
    for(const id of via){
     check(id!==m.current&&m.edges.some(e=>e.includes(m.current)&&e.includes(id)),'地点不相邻，请选择经过的节点')
     set.add(id);m.trail.push(id);m.current=id
    }
   }
   else throw Error('未知地图动作')
   m.known=[...set]
  }
  const next={rev:state.rev+1,map:validate(b.action==='import'?b.map:m)}
  write('node-map',next);state=next;if(onChange)onChange(next)
  return view(true)
 }
 return {view,update}
}
