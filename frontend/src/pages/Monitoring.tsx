import Result from '../components/Result'
import {AuditExport} from '../components/AuditExport'
import {useState} from 'react'
import {api,useData} from '../api'
import {Panel,Empty,Loading,Events,Search,date,short,label,eventName,useAction} from '../components/UI'
import type {Entry,Profile,Rules} from '../types'

export function ActivityLog({alerts}:{alerts:boolean}){
 const [history,pages]=useState<number[]>([]),[query,filter]=useState(''),[verification,show]=useState('')
 const a=useAction(),cursor=history.at(-1)
 const {data,error}=useData<Entry[]>(alerts?'security/alerts?offset='+history.length*100:'audit/logs'+(cursor?'?before='+cursor:''))
 return <Panel title={alerts?'Security alerts':'Audit trail'} tools={<Search placeholder="Filter this page" value={query} onChange={filter}/>}>
 <p>{alerts?'Review warnings and blocked actions. Select an alert to inspect the event.':'Review account and agent activity. Verify the chain to check recorded events and checkpoint coverage.'}</p>
 {!alerts&&<div className="row wrap"><button className="fit" disabled={a.busy} onClick={()=>a.run(async()=>show(JSON.stringify(await api('audit/verify'),null,2)))}>Verify audit chain</button><AuditExport/></div>}
 {a.error}{verification&&<Result raw={verification}/>}
 {data?<Events rows={data.filter(r=>[eventName(r.kind),label(r.kind),r.severity,r.agent_id].join(' ').toLowerCase().includes(query.toLowerCase()))}/>:<Loading error={error}/>}
 {(history.length>0||data?.length===100)&&<div className="row"><button disabled={!history.length} onClick={()=>pages(history.slice(0,-1))}>Previous</button><button disabled={data?.length!==100} onClick={()=>pages([...history,data?.at(-1)?.sequence||0])}>Next</button></div>}</Panel>
}
export function SettingsPage({profile,logout,toggle,light}:{profile:Profile;logout:()=>Promise<void>;toggle:()=>void;light:boolean}){
 const sessions=useData<{id:string;expires_at:string;created_at:string}[]>('auth/sessions'),model=useData<{model:string;installed:boolean;direct_only?:boolean}>('runtime/status'),a=useAction()
 return <><Panel title={profile.login}><p>{label(profile.role)} account</p><h3>Local AI planner</h3>
 {model.data?.direct_only?<p>Direct requests only. Choose an action and submit it for approval.</p>:model.data?<strong>{model.data.model.startsWith('smollm2:')?'SmolLM2 · 135M Instruct · Q4_0':model.data.model} · {model.data.installed?'Installed':'Unavailable'}</strong>:<Loading error={model.error}/>}
 <div className="row wrap"><button onClick={toggle}>Use {light?'dark':'light'} theme</button><button onClick={logout}>Sign out</button></div></Panel>
 <Panel title="Sessions"><p>Revoke a session to sign out on another device.</p>{a.error}{sessions.data?sessions.data.map(s=><div className="line" key={s.id}><span className="grow">{short(s.id)} · {date(s.created_at)}<small>Expires {date(s.expires_at)}</small></span>
 {s.id===profile.session?'Current':<button disabled={a.busy} onClick={()=>a.run(async()=>{await api('auth/sessions/'+s.id,'DELETE')},'Session revoked')}>Revoke</button>}</div>):<Loading error={sessions.error}/>}</Panel></>
}
export function Admin(){
 const failures=useData<{kind:string;created_at:string;owner_id:string|null}[]>('auth/failures'),policy=useData<{id:string;rules:Rules}>('security/policy'),a=useAction()
 return <><Panel title="Workspace risk policy">{policy.data?<form key={policy.data.id} className="stack" onSubmit={e=>{
 e.preventDefault();const values=Object.fromEntries(Array.from(new FormData(e.currentTarget),([k,v])=>[k,Number(v)]))
 a.run(async()=>{await api('security/policy','PUT',values)},'Risk policy updated')
 }}>{Object.entries(policy.data.rules).map(([k,v])=><label key={k}>{label(k)}<input type="number" required name={k} defaultValue={v}/></label>)}{a.error}<button disabled={a.busy}>Save policy</button></form>:<Loading error={policy.error}/>}</Panel>
 <Panel title="Authentication failures">{failures.data?failures.data.length?failures.data.map((f,i)=><div key={i} className="line"><strong>{label(f.kind)}</strong><span>{date(f.created_at)}</span><small>Account {short(f.owner_id)}</small></div>):<Empty>No authentication failures recorded.</Empty>:<Loading error={failures.error}/>}</Panel></>
}
