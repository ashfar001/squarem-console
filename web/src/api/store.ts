import {useEffect,useSyncExternalStore} from 'react';
import type {Person,Workspace} from '../contracts';
import {ApiError,get} from './client';
export interface WorkspaceState {data:Workspace|null;loading:boolean;error:string}
const POLL_MS=15000;
let state:WorkspaceState={data:null,loading:false,error:''};
const listeners=new Set<()=>void>();
let inflight:Promise<void>|null=null;
let pollers=0;let timer:ReturnType<typeof setInterval>|undefined;
function set(next:Partial<WorkspaceState>){state={...state,...next};listeners.forEach(fn=>fn())}
export const getWorkspaceState=()=>state;
export function subscribeWorkspace(fn:()=>void){listeners.add(fn);return()=>{listeners.delete(fn)}}
/** Load (or reload) the whole read model from the server. Resolves when finished; failures land in `error`. */
export function refreshWorkspace(){
 if(inflight)return inflight;
 set({loading:!state.data,error:''});
 inflight=get<Workspace>('/api/app/bootstrap').then(data=>{set({data,loading:false,error:''})},(error:unknown)=>{
  if(error instanceof ApiError&&error.status===401){set({data:null,loading:false,error:''});return}
  set({loading:false,error:error instanceof Error?error.message:'Could not load the workspace.'});
 }).finally(()=>{inflight=null});
 return inflight;
}
/** Forget everything (sign-out). */
export function resetWorkspace(){state={data:null,loading:false,error:''};inflight=null;listeners.forEach(fn=>fn())}
function sync(){
 if(pollers>0&&!timer)timer=setInterval(()=>{if(state.data&&!document.hidden)void refreshWorkspace()},POLL_MS);
 if(pollers===0&&timer){clearInterval(timer);timer=undefined}
}
/** Poll the server every 15 s while the calling screen is mounted (Live, Alerts, Sessions). */
export function usePolling(){useEffect(()=>{pollers++;sync();return()=>{pollers--;sync()}},[])}
export function useWorkspace(){
 const snapshot=useSyncExternalStore(subscribeWorkspace,getWorkspaceState,getWorkspaceState);
 return {data:snapshot.data,loading:snapshot.loading,error:snapshot.error,refresh:refreshWorkspace};
}
/** For screens that only render once the first bootstrap has loaded. */
export function useData():Workspace{
 const {data}=useWorkspace();
 if(!data)throw new Error('Workspace not loaded');
 return data;
}
/** The server already scopes every list to the caller; these remain so feature code keeps compiling. */
export const visibleProjects=(data:Workspace,_user?:Person)=>data.projects;
export const visibleProjectIds=(data:Workspace,user?:Person)=>new Set(visibleProjects(data,user).map(p=>p.id));
export const scopedData=<T extends Workspace>(data:T,_user?:Person):T=>data;
export const pollInterval=POLL_MS;
