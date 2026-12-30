export type Profile={id:string;login:string;role:string;session:string;endpoints:string[]}
export type Permission={resource_id:string;tool:string;action:string}
export type Agent={id:string;name:string;role:string;status:string;created_at?:string;permissions:Permission[]}
export type Resource={id:string;name:string;classification:string;version:number}
export type Task={id:string;purpose:string;agent_id:string;session_id:string;completed_at:string|null}
export type Risk={score:number;band:string;factors:Record<string,number>;max_uses:number;requirement:string;reason?:string}
export type Entry={id:string;kind:string;severity:string;created_at:string;agent_id:string|null;details:{risk?:Risk;request_id?:string;legacy?:boolean};sequence?:number;digest?:string;previous_digest?:string}
export type Report={from:string;until:string;agents_now:Record<string,number>;requests:Record<string,number>;grant_states:Record<string,number>;blocked_attempts:number;blocked_transmissions:number;high_risk_requests:number;sensitive_detections:number;request_risk_bands:Record<string,number>;daily_utc:{date:string;events:number;alerts:number}[];operation_risk:{count:number;peak:number|null;mean:number|null}}
export type Consent={id:string;created_at:string;status:string;expires_at:string|null;uses:number|null;max_uses:number|null;snapshot:{
  session:string;agent:string;agent_name:string;name:string;fields:string[];sensitivity:string;risk?:Risk
  context:Permission & {task_id:string;purpose:string;destination:string}
  protected?:{record_id?:string;recipient_name?:string;retention_seconds?:number;cross_session?:boolean;bytes?:number}
  web?:{payload:{method:string;format:string;fields:string[];filename?:string;bytes:number}}
}}
export type Item={id:string;agent_id:string;recipient_id?:string;resource_id:string;classification:string;created_at:string;expires_at:string}
export type Rules={medium:number;high:number;critical:number;low_uses:number;medium_uses:number}

