import {useState} from 'react'
import {ArrowRight, Bot,Eye,EyeOff,Fingerprint,KeyRound,LockKeyhole,ShieldCheck,UserRound} from 'lucide-react'
import {signIn} from '../api'
import type {Profile} from '../types'
import {Logo} from '../components/UI'

function Illustration(){
 return <svg viewBox="0 0 560 390" className="art" aria-hidden="true">
 <defs>
  <linearGradient id="tile" x2="1" y2="1"><stop stopColor="#b5a2ff"/><stop offset=".42" stopColor="#6549ec"/><stop offset="1" stopColor="#241860"/></linearGradient>
  <linearGradient id="glass" x2=".8" y2="1"><stop stopColor="#a8a7ff"/><stop offset=".55" stopColor="#714df3"/><stop offset="1" stopColor="#3928b6"/></linearGradient>
  <linearGradient id="rim"><stop stopColor="#a4f1ff"/><stop offset=".47" stopColor="#f0e7ff"/><stop offset="1" stopColor="#9a75ff"/></linearGradient>
  <filter id="glow" x="-80%" y="-80%" width="260%" height="260%"><feGaussianBlur stdDeviation="10"/></filter>
  <path id="plate" d="M125 218 Q109 210 126 201 L262 132 Q280 124 298 132 L434 201 Q451 210 435 218 L298 287 Q280 295 262 287Z"/>
  <path id="crest" d="M280 43Q319 73 369 80V142Q369 210 280 252Q191 210 191 142V80Q239 73 280 43Z"/>
 </defs>
 <g fill="none" stroke="#8971ed" strokeWidth="1.4">{[false,true].map(b=><g key={String(b)} transform={b?'translate(560) scale(-1 1)':''}>
 <path opacity=".6" d="M172 186L79 139V91M120 242H26M159 301L91 337H35M166 271L87 293L36 269M224 168L140 122V61"/>
 <path strokeDasharray="4 5" d="M216 316L157 349V373M140 211L39 160V125"/>
 {[[26,242],[35,337],[140,61],[39,125],[157,373]].map(([x,y])=><circle key={x} cx={x} cy={y} r="3.5" fill="#aca0ff"/>)}</g>)}</g>
 <ellipse cx="280" cy="280" rx="126" ry="40" fill="#7b4eff" opacity=".5" filter="url(#glow)"/>
 {[64,37,10].map((dy,i)=><g key={dy} transform={'translate(0 '+dy+')'}>
 <use href="#plate" y="10" fill="#27195b" stroke="#6653d3" strokeWidth="2"/>
 <use href="#plate" y="5" fill="url(#tile)" stroke="#8674fa" strokeWidth="4"/>
 <use href="#plate" fill={i===2?'url(#tile)':'#302267'} stroke="url(#rim)" strokeWidth="1.6"/>
 </g>)}
 <use href="#crest" fill="#947bff" filter="url(#glow)"/><use href="#crest" x="8" y="6" fill="#33218f" stroke="#997dff" strokeWidth="3"/>
 <use href="#crest" fill="url(#glass)" stroke="url(#rim)" strokeWidth="5"/>
 <use href="#crest" transform="translate(42 22) scale(.85)" fill="none" stroke="#ddd9ff" strokeOpacity=".48" strokeWidth="1.8"/>
 <path d="M245 143L270 168L318 116" fill="none" stroke="white" strokeWidth="14" strokeLinecap="round" strokeLinejoin="round"/>
 {[[79,89,Bot],[480,139,Fingerprint],[80,293,KeyRound],[474,296,LockKeyhole]].map(([x,y,Icon]:any)=><g key={x} transform={'translate('+x+' '+y+')'}><rect x="-25" y="-25" width="50" height="50" rx="14" fill="#201c41" stroke="#796cbd"/><Icon x="-12" y="-12" color="#c8c0ff" size={24}/></g>)}
 </svg>
}
export default function Auth({enter}:{enter:(p:Profile)=>void}){
 const [register,toggle]=useState(false),[visible,show]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState('')
 function switchMode(){toggle(!register);setError('');show(false)}
 return <div className="auth"><aside className="showcase"><Logo/><div className="pitch"><Illustration/><h1>Every agent.<br/><em>Under your control.</em></h1>
 <p>Review permissions, protect private data and trace every decision from one console.</p></div>
 <div className="row tiny"><ShieldCheck size={16}/> ConsentGuard-X &nbsp; / &nbsp; Agent security</div></aside>
 <main className="entry"><div className="login stack"><div className="mobileLogo"><Logo/></div>
 <div className="eyebrow"><i/> SECURITY CONSOLE</div>
 <div><h1>{register?'Create account':'Welcome back'}</h1><p>{register?'Set up your private agent workspace.':'Sign in to manage your AI agents.'}</p></div>
 <form className="stack" key={String(register)} onSubmit={async e=>{e.preventDefault();const values=new FormData(e.currentTarget);setBusy(true);setError('')
 try{enter(await signIn(String(values.get('login')),String(values.get('password')),register))}
 catch(err){setError((err as Error).message)}finally{setBusy(false)}}}>
 <label>Username or email<div className="inputRow"><UserRound/><input name="login" required autoComplete="username" minLength={3} maxLength={128} pattern="[A-Za-z0-9][A-Za-z0-9@._+\-]*" placeholder="Enter username or email"/></div></label>
 <label>Password{register&&<small>Use at least 12 characters.</small>}<div className="inputRow"><LockKeyhole/><input name="password" autoComplete={register?'new-password':'current-password'} type={visible?'text':'password'} minLength={12} maxLength={256} required placeholder={register?'At least 12 characters':'Enter your password'}/><button type="button" className="icon" aria-label={visible?'Hide password':'Show password'} onClick={()=>show(!visible)}>{visible?<EyeOff/>:<Eye/>}</button></div></label>
 {error&&<p className="error" role="alert">{error}</p>}
 <button className="primary big" disabled={busy}>{busy?'Please wait…':register?'Create account':'Sign in'}<ArrowRight/></button>
 </form>
 <p className="center">{register?'Already registered?':'New to ConsentGuard-X?'} <button className="link" disabled={busy} onClick={switchMode}>{register?'Sign in':'Create account'}</button></p>
 <div className="secure row"><LockKeyhole size={15}/> Local workspace · Session-based access</div>
 </div></main></div>
}
