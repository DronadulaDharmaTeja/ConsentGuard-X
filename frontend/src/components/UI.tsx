import {useEffect,useRef,useState, type ReactNode} from 'react'
import {Check,ChevronRight,Inbox,LoaderCircle,ShieldCheck,X} from 'lucide-react'
import {change,notify} from '../api'
import type {Entry,Risk} from '../types'

export const label=(s:string)=>s.replaceAll('_',' ').replace(/^./,c=>c.toUpperCase())
export const short=(s?:string|null)=>s?s.slice(0,8):'—'
export const date=(value?:string|null)=>value?new Date(value).toLocaleString(undefined,{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'}):'—'
export function Logo(){return <span className="brand"><i><ShieldCheck size={23}/></i>ConsentGuard<span>-X</span></span>}
export function Badge({value}:{value:string}){return <span className={'badge '+value}>{label(value)}</span>}
export function Empty({children}:{children:ReactNode}){return <div className="empty"><Inbox/>{children}</div>}
export function Loading({error}:{error?:string}){return error?<div role="alert" className="error">{error}</div>:<div className="empty"><LoaderCircle className="animate-spin"/>Loading…</div>}
export function Panel({title,tools,children}:{title:string;tools?:ReactNode;children:ReactNode}){return <section className="panel"><div className="row between"><h2>{title}</h2>{tools}</div>{children}</section>}
export function Dialog({title,close,children}:{title:string;close:()=>void;children:ReactNode}){
 const ref=useRef<HTMLDialogElement>(null)
 useEffect(()=>{const node=ref.current!;node.showModal();return()=>node.close()},[])
 return <dialog ref={ref} onCancel={close} onClick={e=>{if(e.target===ref.current)close()}}><div className="stack"><div className="row between"><h2>{title}</h2><button className="icon" aria-label="Close" onClick={close}><X/></button></div>{children}</div></dialog>
}
export function useAction(){
 const [error,setError]=useState(''),[busy,setBusy]=useState(false)
 async function run(fn:()=>Promise<void>,msg=''){
  if(busy)return
  setBusy(true);setError('')
  try{await fn();change();if(msg)notify(msg)}
  catch(e){setError(e instanceof Error?e.message:'Action failed.')}
  finally{setBusy(false)}
 }
 return {busy,run,error:error?<p className="error" role="alert">{error}</p>:null}
}
export function Search({value,onChange,placeholder}:{value:string;onChange:(s:string)=>void;placeholder:string}){
 return <input type="search" className="filter" value={value} placeholder={placeholder} aria-label={placeholder} onChange={e=>onChange(e.target.value)}/>
}
export function RiskDetails({risk}:{risk:Risk}){
 return <div className="stack small"><div className="row"><Badge value={risk.band}/><b>{risk.score}/100</b><span>{label(risk.requirement)}</span></div>
 {Object.entries(risk.factors).filter(([,points])=>points!==0).map(([k,v])=><div className="row between" key={k}><span>{label(k)}</span><b>+{v}</b></div>)}</div>
}
export const eventName=(kind:string)=>({
 privacy_personal:'Personal information detected',
 web_preview_endpoint_not_enabled:'Website check outside allowed destinations',
 authorized_metadata_read:'Document metadata read',
 planner_proposed_read:'Planner proposed a document read',
 agent_token_issued:'Agent session issued'
} as Record<string,string>)[kind]||label(kind)
export function Events({rows}:{rows:Entry[]}){
 const [selected,select]=useState<Entry>()
 return <>{!rows.length?<Empty>No matching activity</Empty>:<div className="lines">{rows.map(item=><button key={item.id} className="line" onClick={()=>select(item)}>
 <i className={'signal '+item.severity}>{item.severity==='info'?<Check/>:<ShieldCheck/>}</i>
 <span className="grow"><strong>{eventName(item.kind)}</strong><small>{item.agent_id?'Agent '+short(item.agent_id):'Account'} · {date(item.created_at)}</small></span>
 <Badge value={item.severity}/><ChevronRight size={15}/></button>)}</div>}
 {selected&&<Dialog title={eventName(selected.kind)} close={()=>select(undefined)}><Badge value={selected.severity}/><p>{new Date(selected.created_at).toLocaleString()}</p>
 {selected.details.risk&&<RiskDetails risk={selected.details.risk}/>}
 <p>{selected.agent_id?'Agent '+short(selected.agent_id):'Account activity'}{selected.sequence?' · Event '+selected.sequence:''}</p><details><summary>Technical details</summary><pre>{JSON.stringify(selected,null,2)}</pre></details></Dialog>}</>
}

