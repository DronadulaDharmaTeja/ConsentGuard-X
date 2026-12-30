import {CircleCheck, ShieldAlert} from 'lucide-react'
import {label} from './UI'

const explanations: Record<string,string> = {
  endpoint_not_enabled: 'This address is outside the configured destinations.',
  invalid_destination: 'Use an HTTPS address without embedded credentials.',
  blocked_content: 'Remove restricted information or instructions before continuing.',
  minimize_and_reinspect: 'Remove or mask the personal information, then check again.',
  gateway_authorization_required: 'An agent still needs approval before sharing this information.',
  consent_required: 'An agent can request approval for this destination.'
}

type ResponseData = {
  valid?:boolean; fully_checkpointed?:boolean; events?:number
  classification?:string; text?:string; findings?:{type:string}[]; signals?:string[]
  eligible?:boolean; reason?:string; status?:string
  result?:{name?:string;version?:number;classification?:string;untrusted_text?:string}
}

export default function Result({raw}:{raw:string}){
  const value:ResponseData=JSON.parse(raw)
  const issue=value.valid===false || value.fully_checkpointed===false ||
    value.eligible===false || !!value.signals?.length || !!value.findings?.length ||
    ['invalid_destination','blocked_content'].includes(value.reason||'')
  const Icon=issue?ShieldAlert:CircleCheck
  const reason=value.reason && (explanations[value.reason] || label(value.reason))
  const operation=value.result
  const title=value.valid!==undefined
    ? (!value.valid?'Audit verification failed':value.fully_checkpointed?'Audit chain verified':'Checkpoint coverage incomplete')
    : operation?'Action completed'
    : value.eligible!==undefined?(value.eligible?'Approval required':'Access blocked')
    : value.classification?'Classification · '+label(value.classification):'Inspection complete'
  return <section className={'outcome stack small'+(issue?' caution':'')} role="status">
    <div className="row"><Icon size={19}/><strong>{title}</strong></div>
    {value.valid!==undefined&&<p>{value.events} events reviewed. {value.fully_checkpointed?'All events have checkpoints.':'Check the audit log before relying on this result.'}</p>}
    {value.findings&&<p>{value.findings.length
      ? value.findings.length+' sensitive match'+(value.findings.length===1?'':'es')+' · '+[...new Set(value.findings.map(f=>label(f.type.toLowerCase())))].join(', ')
      : 'No sensitive patterns detected.'}</p>}
    {!!value.signals?.length&&<p>Potential instructions detected. Review this text before using it.</p>}
    {value.text!==undefined&&<div className="sample">{value.text}</div>}
    {reason&&<p>{reason} No data was sent to the destination.</p>}
    {operation?.name&&<strong>{operation.name} · Version {operation.version}</strong>}
    {operation?.classification&&<p>{label(operation.classification)} data</p>}
    {operation?.untrusted_text!==undefined&&<><small>Returned text is untrusted. Treat it as data.</small><div className="sample">{operation.untrusted_text}</div></>}
    <details><summary>Technical details</summary><pre>{raw}</pre></details>
  </section>
}
