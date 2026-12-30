import Result from '../components/Result'
import {useState} from 'react'
import {api,worker,go,useData} from '../api'
import {Panel,Dialog,Search,RiskDetails,Loading,Empty,date,Badge,useAction} from '../components/UI'
import type {Consent,Profile} from '../types'
import {webPayload} from './Agents'

export default function Consents({pending,profile}:{pending:boolean;profile:Profile}){
 const [offset,page]=useState(0),[query,search]=useState(''),[selected,select]=useState<Consent>()
 const {data,error}=useData<Consent[]>('consents?pending='+pending+'&offset='+offset)
 const rows=data?.filter(c=>[c.status,c.snapshot.agent_name,c.snapshot.name,c.snapshot.context.purpose,c.snapshot.context.action].join(' ').toLowerCase().includes(query.toLowerCase()))
 return <Panel title={pending?'Awaiting approval':'Consent history'} tools={<Search value={query} onChange={search} placeholder="Filter this page"/>}>
 {!rows?<Loading error={error}/>:!rows.length?<Empty><strong>{query?'No matches on this page':pending?'You’re all caught up':'No consent requests yet'}</strong><span>{query?'Try an agent name, purpose or action.':pending?'New requests will appear here for your review.':'Start a task from an agent’s profile to request access.'}</span></Empty>:rows.map(c=><button key={c.id} className="line" onClick={()=>select(c)}>
 <span className="grow">{c.snapshot.agent_name} · {c.snapshot.context.action} · {c.snapshot.name}<small>{c.snapshot.context.purpose} · {date(c.created_at)}</small></span>
 {c.snapshot.risk&&<Badge value={c.snapshot.risk.band}/>}<Badge value={c.status}/></button>)}
 {(offset>0||data?.length===100)&&<div className="row"><button disabled={!offset} onClick={()=>page(offset-100)}>Previous</button><button disabled={data?.length!==100} onClick={()=>page(offset+100)}>Next</button></div>}
 {selected&&<Review c={selected} profile={profile} close={()=>select(undefined)}/>}</Panel>
}
function Review({c,profile,close}:{c:Consent;profile:Profile;close:()=>void}){
 const [uses,set]=useState(1),[seconds,time]=useState(300),[text,input]=useState(''),[result,show]=useState('')
 const a=useAction(),s=c.snapshot,p=s.web?.payload,d=s.protected,ctx=s.context
 const post=p?.method==='POST',write=['store','send'].includes(ctx.action),same=s.session===profile.session
 const key=useState(()=>crypto.randomUUID())[0]
 function decide(action:string){
  a.run(async()=>{
   const payload=post&&['approve','run'].includes(action)?webPayload(p.format,text,p.filename||''):undefined
   if(action==='run'){
    const data=d?(write?{text,retention_seconds:d.retention_seconds}:{record_id:d.record_id}):undefined
    const response=await worker(s.agent,'runtime/resume',{consent_id:c.id,idempotency_key:key,data,payload})
    input('');show(JSON.stringify(response,null,2));return
   }
   await api('consents/'+c.id+'/'+action,'POST',action==='approve'?{duration_seconds:seconds,max_uses:uses,confirmed_text:write?text:undefined,confirmed_payload:payload}:{})
   close();if(action==='approve')go('consents')
  },action==='approve'?'Approved. Open the grant to run it.':action==='run'?'Action completed':action==='reject'?'Request rejected':'Access revoked')
 }
 return <Dialog title={result?'Operation result':s.agent_name+' · '+ctx.action} close={close}>{result?<Result raw={result}/>:<>
 <Badge value={c.status}/><strong>{ctx.purpose}</strong><p>{s.name} ({s.sensitivity}) → {d?.recipient_name||ctx.destination}</p>
 <p>{ctx.tool} · Fields: {p?.fields?.join(', ')||s.fields.join(', ')}</p>
 {d&&<p>{d.bytes!=null&&d.bytes+' bytes · '}{d.retention_seconds?'Retain for '+d.retention_seconds+' seconds':'Record '+d.record_id?.slice(0,8)} {d.cross_session?'· Previous session':''}</p>}
 {p&&<p>{p.method} {p.format} {p.filename} · {p.bytes} bytes</p>}
 {s.risk&&<RiskDetails risk={s.risk}/>}
 {c.expires_at&&<p>{c.uses}/{c.max_uses} uses · Expires {date(c.expires_at)}</p>}
 {!same&&<p>Approval and execution require the original session.</p>}
 {same&&(post||write)&&['pending','approved'].includes(c.status)&&<label>Confirm exact {post&&p.format!=='text'?'JSON fields':'text'}<textarea value={text} onChange={e=>input(e.target.value)}/></label>}
 {a.error}
 {c.status==='pending'&&<>{same&&<div className="cols"><label>Uses (1–{s.risk?.max_uses||1})<input type="number" min={1} max={s.risk?.max_uses||1} value={uses} onChange={e=>set(+e.target.value)}/></label><label>Seconds (1–{s.risk?.band==='high'?300:3600})<input type="number" min={1} max={s.risk?.band==='high'?300:3600} value={seconds} onChange={e=>time(+e.target.value)}/></label></div>}
 <div className="row"><button className="danger" disabled={a.busy} onClick={()=>decide('reject')}>Reject</button><button className="primary" disabled={!same||a.busy||!Number.isInteger(uses)||uses<1||uses>(s.risk?.max_uses||1)||!Number.isInteger(seconds)||seconds<1||seconds>(s.risk?.band==='high'?300:3600)||((write||post)&&!text)} onClick={()=>decide('approve')}>{uses===1?'Approve once':'Approve limited access'}</button></div></>}
 {c.status==='approved'&&<div className="row"><button className="danger" disabled={a.busy} onClick={()=>decide('revoke')}>Revoke</button><button className="primary" disabled={!same||a.busy} onClick={()=>decide('run')}>Run approved action</button></div>}
 </>}</Dialog>
}
