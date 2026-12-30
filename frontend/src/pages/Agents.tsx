import {useState} from 'react'
import {ArrowLeft,ArrowRight,Bot,Plus,Play,Trash2} from 'lucide-react'
import {api,worker,go,notify,useData} from '../api'
import type {Agent,Profile,Resource,Permission,Task,Item} from '../types'
import {Panel,Loading,Empty,Search,Badge,useAction,date,label,short} from '../components/UI'

export function Agents(){
 const {data,error}=useData<Agent[]>('agents')
 const [q,set]=useState('')
 const rows=data?.filter(a=>(a.name+' '+a.role+' '+a.status).toLowerCase().includes(q.toLowerCase()))
 return <><div className="heading"><div><h1>AI agents</h1><p>Manage identities, tools and resource access.</p></div>
 <button className="primary" onClick={()=>go('agents/new')}><Plus/>New agent</button></div>
 <Panel title="Agent directory" tools={<Search placeholder="Search agents" value={q} onChange={set}/>}>
 {!rows?<Loading error={error}/>:rows.length?<div className="lines">{rows.map(a=><button key={a.id} className="line" onClick={()=>go('agents/'+a.id)}><i className="signal purple"><Bot/></i><span className="grow"><strong>{a.name}</strong><small>{label(a.role)} · {short(a.id)}</small></span><Badge value={a.status}/><ArrowRight/></button>)}</div>:<Empty>{q?'No match':'Choose New agent to set up a role and grant access to a resource.'}</Empty>}</Panel></>
}

const scopes:Record<string,string[]>={documents:['read'],browser:['visit','submit','upload'],memory:['store','retrieve'],messages:['send','receive']}
const empty:Agent={id:'',name:'',role:'assistant',status:'active',permissions:[]}
export function Details({id,profile}:{id:string;profile:Profile}){
 const agent=useData<Agent>(id==='new'?'':'agents/'+id)
 const assets=useData<Resource[]>('resources')
 const data=id==='new'?empty:agent.data
 if(!data||!assets.data)return <Loading error={agent.error||assets.error}/>
 return <><div className="heading"><div><button className="link" onClick={()=>go('agents')}><ArrowLeft/>AI agents</button><h1>{data.name||'New agent'}</h1></div>{data.id&&<Badge value={data.status}/>}</div>
 {data.id&&data.status==='active'&&<TaskForm agent={data} resources={assets.data} profile={profile}/>}
 <Edit agent={data} resources={assets.data}/>
 {data.id&&<Activity agent={data} profile={profile}/>}</>
}

function Edit({agent,resources}:{agent:Agent;resources:Resource[]}){
 const [name,setName]=useState(agent.name),[role,setRole]=useState(agent.role),[status,setStatus]=useState(agent.status)
 const [permissions,setScopes]=useState(agent.permissions)
 const [resource,setResource]=useState(''),[classification,classify]=useState('private')
 const a=useAction()
 function toggle(item:Permission,checked:boolean){
  setScopes(checked?[...permissions,item]:permissions.filter(p=>!(p.resource_id===item.resource_id&&p.action===item.action&&p.tool===item.tool)))
 }
 return <Panel title="Agent configuration">
 <form className="stack" onSubmit={e=>{e.preventDefault();void a.run(async()=>{
 const result=await api<Agent>(agent.id?'agents/'+agent.id:'agents',agent.id?'PUT':'POST',{name,role,status,permissions});go('agents/'+result.id)
 },'Agent saved')}}>
 <div className="cols"><label>Agent name<input value={name} required maxLength={100} placeholder="Document reviewer" onChange={e=>setName(e.target.value)}/></label>
 <label>Role<select value={role} onChange={e=>{setRole(e.target.value);if(e.target.value==='reader')setScopes(permissions.filter(p=>p.action==='read'))}}><option value="assistant">Assistant</option><option value="reader">Reader</option></select></label>
 <label>Status<select value={status} onChange={e=>setStatus(e.target.value)}>{['active','inactive','suspended'].map(s=><option key={s} value={s}>{label(s)}</option>)}</select></label></div>
 <div><h3>Resource permissions</h3><p>Add a resource name, then choose what this agent can do. All other actions stay blocked.</p></div>
 <div className="row wrap"><input aria-label="Resource name" className="grow" placeholder="Resource name" value={resource} maxLength={100} onChange={e=>setResource(e.target.value)}/>
 <select aria-label="Resource classification" value={classification} onChange={e=>classify(e.target.value)}>{['private','public','confidential'].map(c=><option key={c} value={c}>{label(c)}</option>)}</select>
 <button type="button" disabled={!resource.trim()||a.busy} onClick={()=>a.run(async()=>{await api('resources','POST',{name:resource,classification});setResource('')},'Resource registered')}><Plus/>Add resource</button></div>
 {resources.map(r=><div key={r.id} className="inset stack small"><div className="row between"><b>{r.name}</b><Badge value={r.classification}/></div>
 <div className="checkgrid">{Object.entries(scopes).flatMap(([tool,actions])=>actions.filter(action=>role!=='reader'||action==='read').map(action=><label className="check" key={tool+action}><input type="checkbox" checked={permissions.some(p=>p.resource_id===r.id&&p.action===action&&p.tool===tool)} onChange={e=>toggle({resource_id:r.id,tool,action},e.target.checked)}/>{label(tool)} · {action}</label>))}</div></div>)}
 {agent.id&&<small>Saving changes invalidates this agent’s existing grants and worker tokens.</small>}{a.error}
 <div className="row between"><button className="primary" disabled={a.busy}>{agent.id?'Save changes':'Create agent'}</button>
 {agent.id&&<button type="button" className="danger" disabled={a.busy} onClick={()=>{if(confirm('Delete this agent and its assigned scopes?'))void a.run(async()=>{await api('agents/'+agent.id,'DELETE');go('agents')},'Agent deleted')}}><Trash2/>Delete agent</button>}</div></form></Panel>
}

export function webPayload(format:string,value:string,filename:string){
 if(format==='text')return {format,content:value,filename}
 const fields=JSON.parse(value)
 if(!fields||Array.isArray(fields)||typeof fields!=='object')throw Error('Use a JSON object of text fields.')
 return {format,fields}
}

function TaskForm({agent,resources,profile}:{agent:Agent;resources:Resource[];profile:Profile}){
 const [index,setIndex]=useState(0),[choice,setMode]=useState('model')
 const perm=agent.permissions[index]||agent.permissions[0]
 const [purpose,setPurpose]=useState(''),[text,setText]=useState(''),[format,setFormat]=useState('form')
 const [filename,setFilename]=useState('sample.txt'),[target,setTarget]=useState(''),[ttl,retain]=useState(300)
 const others=useData<Agent[]>('agents'),records=useData<Item[]>(perm?.action==='retrieve'?'memory':perm?.action==='receive'?'messages':'')
 const model=useData<{model:string;installed:boolean;direct_only?:boolean}>('runtime/status')
 const directOnly=model.data?.direct_only===true
 const mode=directOnly?'direct':choice
 const a=useAction()
 if(!perm)return <Panel title="New task"><p>Assign at least one permission below to start a task.</p></Panel>
 const {action,tool,resource_id}=perm
 const write=['store','send'].includes(action),read=['receive','retrieve'].includes(action),web=tool==='browser'
 const candidates=records.data?.filter(r=>r.resource_id===resource_id&&(r.recipient_id||r.agent_id)===agent.id)||[]
 async function start(){
  const destination=web||action==='send'?target:'local'
  const extra=write?{data:{text,retention_seconds:ttl}}:read?{data:{record_id:target}}:web&&action!=='visit'?{payload:webPayload(action==='upload'?'text':format,text,filename)}:{}
  const task=await api<Task>('tasks','POST',{agent_id:agent.id,purpose})
  const plan=mode==='model'
  const path=plan?'runtime/plan':web?'web/access-request':'consents/request'
  const base={task_id:task.id,resource_id,...extra}
  const body=plan?{...base,...(web?{destination}:action==='send'?{recipient_id:target}:{})}:{...base,tool,action,purpose:task.purpose,destination}
  const result=await worker<{status:string;action?:string}>(agent.id,path,body)
  setText('')
  if(result.status==='stopped'){notify('The model stopped without requesting access.');return}
  go('approvals');notify('Approval requested for '+(result.action||action))
 }
 return <Panel title="New task" tools={<Badge value={directOnly?'direct requests':model.data?.installed?'model online':model.data||model.error?'model unavailable':'checking model'}/>}>
 <form className="stack" onSubmit={e=>{e.preventDefault();void a.run(start)}}>
 <div className="cols"><label>Resource and action<select value={index} onChange={e=>{setIndex(+e.target.value);setTarget('');setText('')}}>{agent.permissions.map((p,i)=><option key={i} value={i}>{resources.find(r=>r.id===p.resource_id)?.name} · {p.tool} / {p.action}</option>)}</select></label>
 <label>Planning<select disabled={directOnly} value={mode} onChange={e=>setMode(e.target.value)}>{!directOnly&&<option value="model">SmolLM2 · propose action</option>}<option value="direct">Exact action request</option></select></label></div>
 <label>Purpose<input placeholder={action==="read"?"Read the local document metadata":"Explain why this action is needed"} value={purpose} required maxLength={200} onChange={e=>setPurpose(e.target.value)}/></label>
 {web&&<label>Website<select value={target} required onChange={e=>setTarget(e.target.value)}><option value="">{profile.endpoints.length?'Choose an endpoint':'No endpoints enabled'}</option>{profile.endpoints.map(url=><option key={url}>{url}</option>)}</select></label>}
 {action==='send'&&<label>Recipient<select required value={target} onChange={e=>setTarget(e.target.value)}><option value="">Choose an active recipient</option>{others.data?.filter(r=>r.id!==agent.id&&r.status==='active').map(r=><option key={r.id} value={r.id}>{r.name}</option>)}</select></label>}
 {read&&<label>Record<select required value={target} onChange={e=>setTarget(e.target.value)}><option value="">{records.error?'Cannot load records':!records.data?'Loading records…':candidates.length?'Choose a record':'No eligible records'}</option>{candidates.map(r=><option key={r.id} value={r.id}>{short(r.id)} · {r.classification} · {date(r.created_at)}</option>)}</select></label>}
 {action==='submit'&&<label>Format<select value={format} onChange={e=>setFormat(e.target.value)}><option value="form">Form</option><option value="json">JSON</option></select></label>}
 {action==='upload'&&<label>Filename<input value={filename} required onChange={e=>setFilename(e.target.value)}/></label>}
 {(write||['upload','submit'].includes(action))&&<label>{action==='submit'?'Fields as JSON, e.g. {"note":"blue folder"}':'Text content'}<textarea required maxLength={12000} value={text} onChange={e=>setText(e.target.value)}/><small>Re-enter the exact content for approval and execution. Use synthetic data.</small></label>}
 {write&&<label>Retention in seconds<input type="number" required min="1" max="604800" value={ttl} onChange={e=>retain(+e.target.value)}/></label>}
 <small>{mode==='model'?'The model may propose another eligible action or stop. Review the proposal before approval.':'Creates a pending request without running inference.'}</small>{a.error}
 <button className="primary fit" disabled={a.busy||mode==='model'&&!model.data?.installed}><Play/>{a.busy?'Requesting…':'Request approval'}</button></form></Panel>
}

function Activity({agent,profile}:{agent:Agent;profile:Profile}){
 const tasks=useData<Task[]>('tasks'),logs=useData<{kind:string;created_at:string}[]>('agents/'+agent.id+'/activity')
 const active=tasks.data?.filter(t=>t.agent_id===agent.id&&!t.completed_at&&t.session_id===profile.session)
 const a=useAction()
 return <><Panel title="Open tasks in this session">{active?.length?active.map(t=><div className="row between" key={t.id}><span>{t.purpose}</span><button disabled={a.busy} onClick={()=>a.run(async()=>{await api('tasks/'+t.id+'/complete','POST')},'Task closed')}>Complete task</button></div>):<p>No open tasks</p>}{a.error}</Panel>
 <Panel title="Agent activity">{logs.data?logs.data.map((r,i)=><div className="row between" key={i}><span>{label(r.kind)}</span><small>{date(r.created_at)}</small></div>):<Loading error={logs.error}/>}</Panel></>
}

