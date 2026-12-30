import {useState} from 'react'
import {Download} from 'lucide-react'
import {request,access,change} from '../api'
import {Dialog} from './UI'

const day=(ago:number)=>new Date(Date.now()-ago*86400000).toISOString().slice(0,10)

export function AuditExport(){
 const [open,setOpen]=useState(false)
 const [start,from]=useState(day(6)),[end,to]=useState(day(0))
 const [busy,setBusy]=useState(false),[error,fail]=useState('')
 const [before,cursor]=useState(''),[part,number]=useState(1)
 function reset(){cursor('');number(1);fail('')}
 async function download(){
  if(busy)return
  setBusy(true);fail('')
  try{
   const params=new URLSearchParams({start,end})
   if(before)params.set('before',before)
   const response=await request<Response>('audit/export.xlsx?'+params,'GET',undefined,await access(),true)
   if(!response.headers.get('Content-Type')?.includes('spreadsheetml'))throw Error('Excel file unavailable.')
   const url=URL.createObjectURL(await response.blob())
   const link=document.createElement('a')
   link.href=url
   link.download='audit-'+start+'-'+end+'-part-'+part+'.xlsx'
   document.body.appendChild(link);link.click();link.remove()
   setTimeout(()=>URL.revokeObjectURL(url),60000)
   cursor(response.headers.get('X-Next-Before')||'')
   number(part+1);change()
  }catch(err){fail((err as Error).message)}
  finally{setBusy(false)}
 }
 return <>
 <button onClick={()=>{reset();setOpen(true)}}><Download/>Export Excel</button>
 {open&&<Dialog title="Export audit log" close={()=>{if(!busy)setOpen(false)}}>
 <p>Download your account’s audit events for up to 31 days in UTC. Includes dates, actions, outcomes, severity and IDs. Text, messages and credentials are excluded.</p>
 <form className="stack" onSubmit={e=>{e.preventDefault();void download()}}>
 <div className="cols">
 <label>From<input type="date" required disabled={busy} max={end||day(0)} value={start} onChange={e=>{reset();from(e.target.value)}}/></label>
 <label>Through<input type="date" required disabled={busy} min={start} max={day(0)} value={end} onChange={e=>{reset();to(e.target.value)}}/></label>
 </div>
 <small>Includes all matching dates regardless of the page search. Up to 5,000 events per file and 3 files per minute.</small>
 {error&&<p className="error" role="alert">{error}</p>}
 {part>1&&<p role="status">Part {part-1} prepared. {before?'More events are available.':'All matching events included. Check your downloads.'}</p>}
 {part===1||before?<button className="primary" disabled={busy}><Download/>{busy?'Preparing…':before?'Download part '+part:'Download .xlsx'}</button>:<button type="button" onClick={()=>setOpen(false)}>Done</button>}
 </form></Dialog>}
 </>
}

