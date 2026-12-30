import {useState} from 'react'
import {AreaChart,Area,CartesianGrid,Tooltip,ResponsiveContainer,XAxis,YAxis,PieChart,Pie,Cell} from 'recharts'
import {ArrowUpRight,Bot,ClipboardList,Fingerprint,ShieldBan,Plus,CalendarDays,Clock3,ArrowRight} from 'lucide-react'
import {go,useData} from '../api'
import type {Report,Entry} from '../types'
import {Events,Panel,Loading,Empty,label} from '../components/UI'

const colors=['#42ceb1','#f5bb64','#ff855c','#fa5b87']
const bands=['low','medium','high','critical']
const total=(map:Record<string,number>)=>Object.values(map).reduce((a,b)=>a+b,0)
export default function Dashboard({risk,pending}:{risk:boolean;pending?:number}){
 const [days,set]=useState(7)
 const report=useData<Report>('audit/reports?days='+days)
 const recent=useData<Entry[]>('security/events?limit=6')
 const assessments=useData<Entry[]>(risk?'security/events?limit=100':'')
 const data=report.data
 if(!data)return <Loading error={report.error}/>
 const count=total(data.request_risk_bands)
 const rows=bands.map((name,i)=>({name:label(name),value:data.request_risk_bands[name]||0,fill:colors[i]}))
 const end=new Date(data.until).getTime()
 const chart=Array.from({length:days+1},(_,i)=>{
  const date=new Date(end-(days-i)*86400000).toISOString().slice(0,10)
  return data.daily_utc.find(r=>r.date===date)||{date,events:0,alerts:0}
 })
 const metrics=[
  ['Total agents',total(data.agents_now),Bot,'agents','purple'],['Consent requests',total(data.requests),ClipboardList,'consents','blue'],
  ['Sensitive detections',data.sensitive_detections,Fingerprint,'privacy','amber'],['Blocked transmissions',data.blocked_transmissions,ShieldBan,'alerts','pink']
 ] as const
 const minor=[
  ['Active agents',data.agents_now.active||0,'agents'],['Approved',data.requests.approved||0,'consents'],['Rejected',data.requests.rejected||0,'consents'],
  ['Expired grants',data.grant_states.expired||0,'consents'],['High-risk requests',data.high_risk_requests,'risk']
 ] as const
 return <>
 <div className="heading"><div><h1>{risk?'Risk analytics':'Security overview'}</h1><p>{risk?'Explore assessment factors and policy decisions.':'Monitor agent activity, consent and privacy across your workspace.'}</p></div>
 <div className="row"><label className="period"><CalendarDays/><select aria-label="Reporting period" value={days} onChange={e=>set(+e.target.value)}>{[1,7,30,90].map(n=><option key={n} value={n}>{n===1?'Last 24 hours':'Last '+n+' days'}</option>)}</select></label>
 {!risk&&<button className="primary" onClick={()=>go('agents/new')}><Plus/>New agent</button>}</div></div>
 {!risk?<><div className="metrics">{metrics.map(([name,value,Icon,path,color])=><button className="metric" key={name} onClick={()=>go(path)}>
 <span className={'signal '+color}><Icon/></span><ArrowUpRight/><span>{name}</span><b>{value.toLocaleString()}</b></button>)}</div>
 <div className="strip">{minor.map(([name,value,path])=><button key={name} onClick={()=>go(path)}><span>{name}</span><b>{value}</b></button>)}</div></>:
 <div className="strip">{[['Scored operations',data.operation_risk.count],['Peak score',data.operation_risk.peak],['Average score',data.operation_risk.mean==null?'—':Number(data.operation_risk.mean).toFixed(1)],['Blocked attempts',data.blocked_attempts]].map(([name,n])=><div key={name}><span>{name}</span><b>{n??'—'}</b></div>)}</div>}
 <div className="chartgrid">
 <Panel title="Security activity" tools={<div className="row legend"><span><i/>Events</span><span><i/>Alerts</span></div>}>
 <div className="graph"><ResponsiveContainer width="100%" height="100%"><AreaChart data={chart} margin={{left:-20,right:14,top:10,bottom:0}}>
 <defs>{['#9775ff','#f89572'].map((c,i)=><linearGradient key={c} id={'area'+i} x2="0" y2="1"><stop stopColor={c} stopOpacity=".35"/><stop offset="1" stopColor={c} stopOpacity=".01"/></linearGradient>)}</defs>
 <CartesianGrid vertical={false} stroke="var(--border)" strokeDasharray="3 4"/>
 <XAxis dataKey="date" tickFormatter={d=>new Date(d+'T12:00Z').toLocaleDateString('en-US',{month:'short',day:'numeric',timeZone:'UTC'})} axisLine={false} tickLine={false} minTickGap={22} tickMargin={10}/>
 <YAxis allowDecimals={false} axisLine={false} tickLine={false} tickMargin={8}/>
 <Tooltip contentStyle={{background:'var(--surface)',borderColor:'var(--border)',borderRadius:10}}/>
 {['events','alerts'].map((key,i)=><Area key={key} name={label(key)} dataKey={key} stroke={i?'#f89572':'#9775ff'} strokeWidth={2.5} fill={'url(#area'+i+')'} type="monotone" isAnimationActive={false}/>)}
 </AreaChart></ResponsiveContainer></div></Panel>
 <Panel title="Request risk" tools={!risk&&<button className="icon" aria-label="Risk analytics" onClick={()=>go('risk')}><ArrowUpRight/></button>}>
 <div className="donut"><PieChart width={160} height={160}><Pie data={count?rows:[{value:1,fill:'var(--border)'}]} dataKey="value" startAngle={90} endAngle={-270} innerRadius={57} outerRadius={72} stroke="none" isAnimationActive={false}/></PieChart><div><b>{count}</b><small>Scored</small></div></div>
 <div className="keygrid">{rows.map(r=><span key={r.name}><i style={{background:r.fill}}/>{r.name}<b>{r.value}</b></span>)}</div></Panel></div>
 {!risk?<><button className="banner" onClick={()=>go('approvals')}><i className="signal purple"><Clock3/></i><span className="grow">{pending===undefined?'Review approval queue':pending===0?'No outstanding approvals':pending+' pending approval'+(pending===1?'':'s')}</span>View queue <ArrowRight/></button>
 <Panel title="Recent activity" tools={<button className="link" onClick={()=>go('audit')}>View audit logs <ArrowRight/></button>}>{recent.data?<Events rows={recent.data}/>:<Loading error={recent.error}/>}</Panel></>:
 <Panel title="Risk decisions" tools={<small>From the last 100 events</small>}>{assessments.data?<Events rows={assessments.data.filter(e=>e.details.risk && e.created_at>=data.from)}/>:<Loading error={assessments.error}/>}</Panel>}
 <small>Agent totals are live. Charts use UTC dates. Approval totals include grants that have since expired or been used.</small>
 </>
}
