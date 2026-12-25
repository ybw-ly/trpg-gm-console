import {setTimeout as sleep} from 'node:timers/promises'
const {QQ_URL:url,QQ_GROUP:group,QQ_TOKEN:token}=process.env
const headers={Authorization:'Bearer '+token}
export const qq={status:'未配置',messages:[]}
export function accept(e){
 if(!group||String(e.group_id)!==group||e.message_type!=='group'||!['message','message_sent'].includes(e.post_type))return
 const text=Array.isArray(e.message)?e.message.map(x=>x.type==='text'?x.data.text:'['+x.type+']').join(''):String(e.raw_message||e.message||'')
 if(e.message_id!=null&&qq.messages.some(m=>m.id===e.message_id))return
 qq.messages.unshift({name:e.sender?.card||e.sender?.nickname||'群成员',text:text.slice(0,1500),id:e.message_id})
 qq.messages.splice(80)
}
export async function connect(){
 if(!url||!group||!token)return
 for(;;){
 try{
 qq.status='连接中'
 const r=await fetch(url+'/_events',{headers,redirect:'error'})
 if(!r.ok||!r.headers.get('content-type')?.includes('text/event-stream'))throw Error()
 qq.status='已连接'
 let buf=''
 for await(const part of r.body.pipeThrough(new TextDecoderStream())){
 const lines=(buf+part).split('\n');buf=lines.pop()
 for(const line of lines)if(line.startsWith('data:'))accept(JSON.parse(line.slice(5)))
 }
 }catch{}
 qq.status='已断开，重连中';await sleep(5000)
 }
}
export async function send(text){
 if(qq.status!=='已连接')throw Error('QQ 未连接')
 try{
 const res=await fetch(url+'/send_group_msg',{method:'POST',headers:{...headers,'Content-Type':'application/json'},redirect:'error',signal:AbortSignal.timeout(8000),body:JSON.stringify({group_id:Number(group),message:[{type:'text',data:{text}}]})})
 if(!res.ok||(await res.json()).retcode!==0)throw Error()
 }catch{throw Error('未确认送达，请先检查 QQ 群')}
}