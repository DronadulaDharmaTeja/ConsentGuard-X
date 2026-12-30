import {useEffect,useState} from 'react'
import {Activity,AlertTriangle,Bell,Bot,ChartNoAxesCombined,Check,ChevronRight,ClipboardCheck,Clock3,Database,FileClock,Globe,LayoutDashboard,LogOut,Menu,MessagesSquare,Moon,Search,Settings,ShieldCheck,SlidersHorizontal,Sun,X} from 'lucide-react'
import type {Profile} from './types'
import {api,access,expire,go,Revision,notify} from './api'
import {Dialog,Loading,Logo} from './components/UI'
import Auth from './pages/Auth'
import {lazy,Suspense} from 'react'
const Dashboard=lazy(()=>import('./pages/Dashboard'))
import {Agents,Details} from './pages/Agents'
import Consents from './pages/Consents'
import {Storage,Privacy,Websites} from './pages/Protection'
import {ActivityLog,SettingsPage,Admin} from './pages/Monitoring'

const pages=[
 ['dashboard','Dashboard',LayoutDashboard,'Workspace'],['agents','AI agents',Bot,''],['consents','Consents',ClipboardCheck,''],['approvals','Approvals',Clock3,''],
 ['privacy','Privacy monitor',ShieldCheck,'Protection'],['websites','Website access',Globe,''],['memory','Agent memory',Database,''],['messages','Messages',MessagesSquare,''],
 ['risk','Risk analytics',ChartNoAxesCombined,'Monitoring'],['audit','Audit logs',FileClock,''],['alerts','Security alerts',AlertTriangle,''],
 ['settings','Settings',Settings,'Account'],['admin','Administrator',SlidersHorizontal,'']
] as const
function Workspace({profile}:{profile:Profile}){
 const [hash,route]=useState(location.hash),[drawer,open]=useState(false),[find,search]=useState(false),[key,query]=useState('')
 const [light,theme]=useState(localStorage.getItem('theme')==='light'),[rev,tick]=useState(0),[pending,count]=useState<number>(),[online,live]=useState(false),[notice,setNotice]=useState('')
 const links=pages.filter(([id])=>id!=='admin'||profile.role==='admin')
 const [slug,rawId]=hash.slice(1).split('/')
 const param=rawId==='new'||/^[a-f0-9-]{36}$/i.test(rawId||'')?rawId:''
 const current=links.find(([id])=>id===slug)||pages[0]
 const id=current[0]
 const title=id==='agents'&&param?param==='new'?'New agent':'Agent details':current[1]
 useEffect(()=>{
  const onRoute=()=>{route(location.hash);open(false);search(false);window.scrollTo(0,0)}
  const onKey=(e:KeyboardEvent)=>{if((e.ctrlKey||e.metaKey)&&e.key==='k'){e.preventDefault();search(true);query('')}if(e.key==='Escape')open(false)}
  const onNotice=(e:Event)=>setNotice((e as CustomEvent).detail)
  let timer=0
  const refresh=()=>{clearTimeout(timer);timer=window.setTimeout(()=>tick(r=>r+1),250)}
  window.addEventListener('hashchange',onRoute);window.addEventListener('keydown',onKey);window.addEventListener('notice',onNotice);window.addEventListener('changed',refresh)
  const heartbeat=setInterval(refresh,30000)
  const abort=new AbortController()
  let seq=-1,total=-1
  async function listen(){
   while(!abort.signal.aborted){
    try{
     const res=await fetch('/api/security/stream',{headers:{Authorization:'Bearer '+await access()},signal:abort.signal})
     if(res.status===401){expire();return}
     if(res.status===429){
      live(false)
      const seconds=Math.min(60,Number(res.headers.get('Retry-After'))||60)
      await new Promise(resolve=>setTimeout(resolve,seconds*1000))
      continue
     }
     if(!res.ok||!res.body)throw Error()
     const reader=res.body.pipeThrough(new TextDecoderStream()).getReader()
     let raw=''
     while(true){
      const chunk=await reader.read();if(chunk.done)break
      raw+=chunk.value
      const lines=raw.split('\n');raw=lines.pop()!
      for(const line of lines)if(line.startsWith('data: ')){
       const msg=JSON.parse(line.slice(6))
       live(true);count(msg.pending)
       if(seq!==-1 && seq!==msg.sequence)refresh()
       if(total>=0 && msg.pending>total)notify('New request awaiting approval')
       seq=msg.sequence;total=msg.pending
      }
     }
    }catch{if(!abort.signal.aborted)live(false)}
    if(!abort.signal.aborted)await new Promise(resolve=>setTimeout(resolve,2000))
   }
  }
  void listen()
  return()=>{abort.abort();clearInterval(heartbeat);clearTimeout(timer);window.removeEventListener('hashchange',onRoute);window.removeEventListener('keydown',onKey);window.removeEventListener('notice',onNotice);window.removeEventListener('changed',refresh)}
 },[])
 useEffect(()=>{document.title=title+' · ConsentGuard-X'},[title])
 useEffect(()=>{if(notice){const t=setTimeout(()=>setNotice(''),3800);return()=>clearTimeout(t)}},[notice])
 function toggle(){localStorage.setItem('theme',light?'dark':'light');theme(!light)}
 async function logout(){try{await api('auth/logout','POST');expire();go('dashboard')}catch(e){notify((e as Error).message)}}
 const navigate=(to:string)=>{go(to);open(false);search(false)}
 const matches=links.filter(([,name])=>name.toLowerCase().includes(key.toLowerCase()))
 return <Revision.Provider value={rev}><div className={'shell'+(light?' light':'')}>
 {drawer&&<button className="shade" aria-label="Close menu" onClick={()=>open(false)}/>}
 <aside className={'sidebar '+(drawer?'shown':'')}><Logo/><nav>{links.map(([to,name,Icon,section])=><div key={to}>{section&&<div className="groupTitle">{section}</div>}<a href={'#'+to} onClick={()=>open(false)} aria-current={id===to?'page':undefined}><Icon/>{name}{to==='approvals'&&!!pending&&<b className="count">{pending}</b>}</a></div>)}</nav>
 <div className="row account"><button className="profile" onClick={()=>navigate('settings')}><span className="initial">{profile.login[0].toUpperCase()}</span><span><strong>{profile.login}</strong><small>{profile.role==='admin'?'Administrator':'Personal workspace'}</small></span></button>
 <button aria-label="Sign out" title="Sign out" className="icon" onClick={logout}><LogOut/></button></div></aside>
 <main className="workspace">
 <header className="row"><button className="icon hamburger" aria-label="Menu" onClick={()=>open(true)}><Menu/></button><span className="crumb">Workspace</span><ChevronRight className="crumb" size={14}/><strong>{title}</strong>
 <div className="grow"/><button className="searchBtn" aria-label="Search pages" onClick={()=>{search(true);query('')}}><Search/><span>Search pages</span><kbd>Ctrl K</kbd></button>
 <span className={'status '+(online?'on':'')} title="Event stream"><i/>{online?'Live':'Connecting'}</span>
 <button className="icon" aria-label="Toggle theme" onClick={toggle}>{light?<Moon/>:<Sun/>}</button><button className="icon" aria-label="Security alerts" onClick={()=>navigate('alerts')}><Bell/></button></header>
 <div className="page stack" key={hash}>
 {(id==='dashboard'||id==='risk')&&<Suspense fallback={<Loading/>}><Dashboard risk={id==='risk'} pending={pending}/></Suspense>}
 {id==='agents'&&(param?<Details id={param} profile={profile}/>:<Agents/>)}
 {(id==='consents'||id==='approvals')&&<Consents pending={id==='approvals'} profile={profile}/>}
 {id==='privacy'&&<Privacy/>}{id==='websites'&&<Websites profile={profile}/>}
 {(id==='memory'||id==='messages')&&<Storage messages={id==='messages'}/>}
 {(id==='audit'||id==='alerts')&&<ActivityLog alerts={id==='alerts'}/>}
 {id==='settings'&&<SettingsPage profile={profile} logout={logout} toggle={toggle} light={light}/>}
 {id==='admin'&&profile.role==='admin'&&<Admin/>}
 </div></main>
 {find&&<Dialog title="Go to page" close={()=>search(false)}><input autoFocus placeholder="Search pages" value={key} onChange={e=>query(e.target.value)} onKeyDown={e=>{if(e.key==='Enter'&&matches.length)navigate(matches[0][0])}}/>
 <div className="stack small">{matches.map(([to,name,Icon])=><button key={to} onClick={()=>navigate(to)}><Icon/>{name}</button>)}{!matches.length&&<p>No matching page</p>}</div></Dialog>}
 {notice&&<div className="toast row" role="status"><Activity/>{notice}<button className="icon" aria-label="Dismiss" onClick={()=>setNotice('')}><X/></button></div>}
 </div></Revision.Provider>
}
export default function App(){
 const [profile,setProfile]=useState<Profile|null>(),[error,setError]=useState('')
 useEffect(()=>{
  let active=true
  function reset(){setProfile(null)}
  window.addEventListener('signed-out',reset)
  if(sessionStorage.getItem('cg-session'))api<Profile>('auth/me').then(p=>{if(active)setProfile(p)}).catch(e=>{if(active){setError(e.message);reset()}})
  else reset()
  return()=>{active=false;window.removeEventListener('signed-out',reset)}
 },[])
 if(profile===undefined)return <Loading error={error}/>
 return profile?<Workspace profile={profile}/>:<Auth enter={setProfile}/>
}


