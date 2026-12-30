import {useContext,useEffect,useState,createContext} from 'react'
import type {Profile} from './types'

let token='', expires=0
let rotating:Promise<void>|undefined
let generation=0
const remember='cg-session'
export const Revision=createContext(0)
export function expire(){
  token='';expires=0;generation++
  sessionStorage.removeItem(remember)
  window.dispatchEvent(new Event('signed-out'))
}
function save(data:{access_token:string;expires_in:number}){
  token=data.access_token;expires=Date.now()+data.expires_in*1000
  sessionStorage.setItem(remember,'yes')
}
export async function request<T=unknown>(path:string,method='GET',body?:unknown,bearer='',raw=false):Promise<T>{
  const r=await fetch('/api/'+path,{method,headers:{'Content-Type':'application/json',
    ...(bearer?{Authorization:'Bearer '+bearer}:{}),...(path==='auth/refresh'?{'X-CG-Refresh':'1'}:{})},
    body:body===undefined?undefined:JSON.stringify(body),cache:'no-store'})
  if(!r.ok){
    if(r.status===401 && bearer && bearer===token)expire()
    if(r.status===429)throw Error('Request limit reached. Try again in '+(r.headers.get('Retry-After')||60)+' seconds.')
    const error=await r.json().catch(()=>null)
    throw new Error(typeof error?.detail==='string'?error.detail:'Request failed ('+r.status+'). Check the local API.')
  }
  if(raw)return r as T
  return r.status===204?undefined as T:await r.json()
}
export async function access(){
  if(token && Date.now()<expires-30000)return token
  if(!sessionStorage.getItem(remember))throw new Error('Sign in to continue.')
  const start=generation
  if(!rotating){
    const refresh=async()=>{
      const data=await request<{access_token:string;expires_in:number}>('auth/refresh','POST')
      if(start===generation)save(data)
    }
    rotating=(navigator.locks?navigator.locks.request('cg-refresh',refresh):refresh())
      .catch(e=>{if(start===generation)expire();throw e}).finally(()=>{rotating=undefined})
  }
  await rotating
  if(!token||start!==generation)throw new Error('Session changed.')
  return token
}
export async function api<T=unknown>(path:string,method='GET',body?:unknown){
  return request<T>(path,method,body,await access())
}
export async function signIn(login:string,password:string,register:boolean){
  if(register)await request('auth/register','POST',{login,password})
  save(await request('auth/login','POST',{login,password}))
  return api<Profile>('auth/me')
}
export async function worker<T>(agentId:string,path:string,body:unknown){
  const res=await api<{access_token:string}>('agents/'+agentId+'/token','POST',{})
  return request<T>(path,'POST',body,res.access_token)
}
export function useData<T>(path:string,live=true){
  const rev=useContext(Revision)
  const [state,set]=useState<{key:string;data?:T;error?:string}>({key:''})
  const version=live?rev:0
  useEffect(()=>{
    let active=true
    if(path)api<T>(path).then(data=>{if(active)set({key:path,data})})
      .catch(e=>{if(active)set({key:path,error:e.message})})
    return ()=>{active=false}
  },[path,version])
  return state.key===path?state:{key:path}
}
export const change=()=>window.dispatchEvent(new Event('changed'))
export const notify=(message:string)=>window.dispatchEvent(new CustomEvent('notice',{detail:message}))
export const go=(path:string)=>{location.hash=path}


