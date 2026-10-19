import { useSyncExternalStore } from 'react';
import type { DemoState, Person } from '../contracts';
import { createSeed } from './seed';
const key='squarem-demo-v1';
function restore():DemoState {try{const saved=globalThis.localStorage?.getItem(key);return saved?JSON.parse(saved):createSeed()}catch{return createSeed()}}
let state=restore();const listeners=new Set<()=>void>();
export const repository={getState:()=>state,subscribe:(fn:()=>void)=>{listeners.add(fn);return()=>{listeners.delete(fn)}},update:(fn:(draft:DemoState)=>void)=>{const next=structuredClone(state);fn(next);state=next;try{globalThis.localStorage?.setItem(key,JSON.stringify(state))}catch{/* storage unavailable */}listeners.forEach(fn=>fn())},reset:()=>{state=createSeed();try{globalThis.localStorage?.removeItem(key)}catch{/* storage unavailable */}listeners.forEach(fn=>fn())}};
export function useDemoStore(){return useSyncExternalStore(repository.subscribe,repository.getState,repository.getState)}
export function visibleProjects(data:DemoState,user:Person){return data.projects.filter(p=>user.role==='admin'||p.managerIds.includes(user.id))}
export function visibleProjectIds(data:DemoState,user:Person){return new Set(visibleProjects(data,user).map(p=>p.id))}
export function scopedData(data:DemoState,user:Person):DemoState {if(user.role==='admin')return data;const ids=visibleProjectIds(data,user);return {...data,projects:visibleProjects(data,user),rates:[],devices:[],people:data.people.filter(p=>p.role!=='admin'),tasks:data.tasks.filter(x=>ids.has(x.projectId)),sessions:data.sessions.filter(x=>ids.has(x.projectId)),alerts:data.alerts.filter(x=>ids.has(x.projectId)),files:data.files.filter(x=>ids.has(x.projectId)),dailyReports:data.dailyReports.filter(x=>ids.has(x.projectId)),expenses:data.expenses.filter(x=>ids.has(x.projectId)),invoices:data.invoices.filter(x=>ids.has(x.projectId)),payments:data.payments.filter(x=>data.invoices.some(i=>i.id===x.invoiceId&&ids.has(i.projectId)))}}
export const uid=(prefix='id')=>`${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2,6)}`;
