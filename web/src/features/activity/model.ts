import type { Session } from '../../contracts';
export const worked=(s:Session)=>s.activeSeconds+s.idleSeconds;
const dateKey=(timestamp:number)=>new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Kolkata',year:'numeric',month:'2-digit',day:'2-digit'}).format(timestamp);
/** Allocate aggregate session time proportionally across local midnight boundaries. */
export function dailyWorked(session:Session):[string,number][]{const start=Date.parse(session.start);const end=session.end?Date.parse(session.end):start+(worked(session)+session.breakSeconds)*1000;if(end<=start)return [[dateKey(start),worked(session)]];const result:[string,number][]=[];let cursor=start;let allocated=0;while(cursor<end){const local=new Date(cursor+19800000);const boundary=Date.UTC(local.getUTCFullYear(),local.getUTCMonth(),local.getUTCDate()+1)-19800000;const next=Math.min(end,boundary);const seconds=next===end?worked(session)-allocated:Math.round(worked(session)*(next-cursor)/(end-start));result.push([dateKey(cursor),seconds]);allocated+=seconds;cursor=next}return result}
export function groupedHours(sessions:Session[],group:'person'|'project'|'day') {const totals:Record<string,number>={};for(const s of sessions){const entries=group==='day'?dailyWorked(s):[[group==='person'?s.personId:s.projectId,worked(s)] as [string,number]];for(const [key,n] of entries)totals[key]=(totals[key]||0)+n}return Object.entries(totals).sort((a,b)=>b[1]-a[1])}
/** Overtime is whatever the agent reported after the workday end; the browser never derives its own. */
export const overtime=(sessions:Session[])=>sessions.reduce((n,s)=>n+(s.overtimeSeconds||0),0);
export const overtimeOnDate=(sessions:Session[],date:string,personId?:string)=>sessions.filter(s=>(!personId||s.personId===personId)&&dateKey(Date.parse(s.start))===date).reduce((n,s)=>n+(s.overtimeSeconds||0),0);
export function workedOnDate(sessions:Session[],date:string,personId?:string){return sessions.filter(s=>!personId||s.personId===personId).reduce((sum,s)=>sum+dailyWorked(s).filter(([day])=>day===date).reduce((n,[,seconds])=>n+seconds,0),0)}
const addDays=(date:string,n:number)=>dateKey(Date.parse(date+'T12:00:00+05:30')+n*86400000);
export interface DayBar {date:string;label:string;activeSeconds:number;idleSeconds:number}
/** Seven consecutive days ending `today` minus `offsetDays`, split into active and idle time. */
export function weekSeries(sessions:Session[],today:string,offsetDays=0):DayBar[]{
 const end=addDays(today,-offsetDays);const days=Array.from({length:7},(_,i)=>addDays(end,i-6));
 const totals=new Map(days.map(d=>[d,{active:0,idle:0}]));
 for(const s of sessions){const w=worked(s);if(!w)continue;for(const [date,seconds] of dailyWorked(s)){const bucket=totals.get(date);if(!bucket)continue;const idle=seconds*s.idleSeconds/w;bucket.idle+=idle;bucket.active+=seconds-idle}}
 return days.map(date=>({date,label:new Intl.DateTimeFormat('en-IN',{weekday:'short',timeZone:'Asia/Kolkata'}).format(new Date(date+'T12:00:00+05:30')),activeSeconds:totals.get(date)!.active,idleSeconds:totals.get(date)!.idle}));
}
