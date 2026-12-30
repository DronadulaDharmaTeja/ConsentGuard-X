import Result from '../components/Result'
import {useState} from 'react'
import {api,useData,go} from '../api'
import {Panel,Empty,Loading,Badge,short,date,useAction} from '../components/UI'
import type {Item,Profile} from '../types'
import {webPayload} from './Agents'

export function Storage({messages}:{messages:boolean}){
 const path=messages?'messages':'memory',a=useAction()
 const {data,error}=useData<Item[]>(path)
 return <Panel title={messages?'Agent messages':'Protected memory'} tools={<button onClick={()=>go('agents')}>Start an agent task</button>}>
 <p>{messages?'Only the intended agent can request access to a message.':'This list shows record details only. Reading saved text requires a separate approval.'}</p>{a.error}
 {!data?<Loading error={error}/>:!data.length?<Empty><strong>{messages?'No active messages':'No saved memories'}</strong><span>{messages?'Select an agent with permission to send a message and choose a recipient.':'Choose an agent with storage permission, then request approval to save text.'}</span></Empty>:data.map(r=><div className="line" key={r.id}>
 <span className="grow">{short(r.id)} · Agent {short(r.agent_id)} {r.recipient_id&&'→ '+short(r.recipient_id)}<small>Expires {date(r.expires_at)}</small></span><Badge value={r.classification}/>
 <button className="danger" disabled={a.busy} onClick={()=>{if(confirm('Delete this record permanently?'))a.run(async()=>{await api(path+'/'+r.id,'DELETE')},'Record deleted')}}>Delete</button></div>)}</Panel>
}

export function Privacy(){
 const policy=useData<{locations:boolean;organizations:boolean;version:number}>('privacy/policy')
 const [text,input]=useState(''),[destination,target]=useState(''),[result,show]=useState('')
 const a=useAction()
 function inspect(mode:string){
  show('');a.run(async()=>{
   const body=mode==='analyze'?{text}:mode==='inspect-transmission'?{text,destination}:{text,mode}
   show(JSON.stringify(await api('privacy/'+('mode' in body?'mask':mode),'POST',body),null,2))
  })
 }
 return <><Panel title="Sensitive data inspection"><p>Use synthetic text. Transmission checks do not send data to the destination.</p>
 <label>Sample<textarea placeholder="Try an example such as contact@example.org" value={text} onChange={e=>{input(e.target.value);show('')}}/></label>
 <div className="row wrap">{['analyze','mask','redact'].map(m=><button className="capitalize" disabled={a.busy||!text} key={m} onClick={()=>inspect(m)}>{m}</button>)}</div>
 <label>Destination<input placeholder="https://example.org" value={destination} onChange={e=>{target(e.target.value);show('')}}/></label>
 <button className="fit" disabled={a.busy||!destination||!text} onClick={()=>inspect('inspect-transmission')}>Check transmission</button>
 {a.error}{result&&<Result raw={result}/>}</Panel>
 <Panel title="Detection preferences"><p>Changing these settings requires fresh approval for earlier requests.</p>
 {policy.data?<form className="stack" key={policy.data.version} onSubmit={e=>{
 e.preventDefault();const f=new FormData(e.currentTarget)
 a.run(async()=>{await api('privacy/policy','PUT',{locations:f.has('locations'),organizations:f.has('organizations')})},'Preferences updated')
 }}>{(['locations','organizations'] as const).map(k=><label className="check" key={k}><input name={k} type="checkbox" defaultChecked={policy.data![k]}/>Detect {k}</label>)}<button className="fit" disabled={a.busy}>Save preferences</button></form>:<Loading error={policy.error}/>}</Panel></>
}

export function Websites({profile}:{profile:Profile}){
 const [url,target]=useState(''),[action,set]=useState('visit'),[value,input]=useState(''),[result,show]=useState('')
 const rules=useData<{host:string;rule:string}[]>('web/rules'),a=useAction()
 const hosts=[...new Set(profile.endpoints.map(endpoint=>new URL(endpoint).hostname))]
 return <><Panel title="Website access check"><p>Preview a decision without making an external request.</p>
 <form className="stack" onChange={()=>show('')} onSubmit={e=>{e.preventDefault();a.run(async()=>{
 const visit=action==='visit'
 show(JSON.stringify(await api('web/'+(visit?'validate-url':'inspect-submission'),'POST',visit?{url}:{url,action,payload:webPayload(action==='upload'?'text':'form',value,'sample.txt')}),null,2))
 })}}>
 <label>URL<input placeholder="https://example.org" required type="url" value={url} onChange={e=>target(e.target.value)}/></label>
 <label>Action<select value={action} onChange={e=>set(e.target.value)}><option value="visit">Visit</option><option value="submit">Submit form</option><option value="upload">Upload sample.txt</option></select></label>
 {action!=='visit'&&<label>{action==='submit'?'JSON fields':'Text content'}<textarea required value={value} onChange={e=>input(e.target.value)}/></label>}
 <button className="primary fit" disabled={a.busy}>Check access</button>{a.error}{result&&<Result raw={result}/>}</form></Panel>
 <Panel title="Configured destinations">{!rules.data?<Loading error={rules.error}/>:!hosts.length?<Empty>External access is off. An administrator must configure allowed URLs before agents can visit them.</Empty>:hosts.map(host=><div key={host} className="row wrap"><strong>{host}</strong><Badge value={rules.data?.find(r=>r.host===host)?.rule||'unset'}/>{['allow','deny'].map(rule=><button disabled={a.busy} key={rule} onClick={()=>a.run(async()=>{await api('web/rules','PUT',{host,rule})},'Website rule updated')}>{rule}</button>)}</div>)}</Panel></>
}
