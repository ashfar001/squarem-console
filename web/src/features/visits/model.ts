import type {ApprovalStatus,Expense,Person,PersonTelegram,Project,SiteVisit,VisitPurpose,VisitStatus,Workspace} from '../../contracts';
import {formatDate,formatTime,localDate} from '../../shared/utils';

export const PURPOSE_LABELS:Record<VisitPurpose,string>={survey:'Survey',site_review:'Site review',meeting:'Meeting',other:'Other'};
export const STATUS_LABELS:Record<VisitStatus,string>={open:'In progress',pending:'Pending',approved:'Approved',rejected:'Rejected'};
export type StatusFilter='all'|VisitStatus;

/** Badge tone for an approval status: Pending warn, Approved ok, Rejected danger. */
export function statusTone(status:VisitStatus|ApprovalStatus){return status==='approved'?'success':status==='pending'?'warning':status==='rejected'?'danger':'neutral'}

/** Admins decide everything; managers decide for projects they manage; nobody decides their own submission; workers never decide. */
export function canDecide(user:Person,project:Pick<Project,'managerIds'>|undefined,submitterId:string){
 if(user.role==='worker'||user.id===submitterId)return false;
 if((user.role==='admin'||!!user.canAdminister))return true;
 return !!project&&project.managerIds.includes(user.id);
}
export const canDecideExpense=(user:Person,projects:Project[],expense:Expense)=>expense.status==='pending'&&canDecide(user,projects.find(p=>p.id===expense.projectId),expense.submittedBy);
export const canDecideVisit=(user:Person,projects:Project[],visit:SiteVisit)=>visit.status==='pending'&&canDecide(user,projects.find(p=>p.id===visit.projectId),visit.personId);

/** Pending items this person could decide: they drive the sidebar badge and the overview chip. */
export function pendingApprovals(data:Pick<Workspace,'expenses'|'siteVisits'|'projects'>,user:Person){
 if(user.role==='worker')return {expenses:0,visits:0,total:0};
 const expenses=data.expenses.filter(e=>canDecideExpense(user,data.projects,e)).length;
 const visits=(data.siteVisits||[]).filter(v=>canDecideVisit(user,data.projects,v)).length;
 return {expenses,visits,total:expenses+visits};
}

export const mapsUrl=(latitude:number,longitude:number)=>`https://www.google.com/maps?q=${latitude},${longitude}`;
export const hasCoordinates=(v:Pick<SiteVisit,'latitude'|'longitude'>)=>typeof v.latitude==='number'&&typeof v.longitude==='number';

export interface VisitFilters {worker:string;project:string;status:StatusFilter;from:string;to:string;query?:string}
export const NO_FILTERS:VisitFilters={worker:'all',project:'all',status:'all',from:'',to:'',query:''};
/** Client-side filter over the bootstrap list. Dates are local (IST) days, inclusive. */
export function filterVisits(visits:SiteVisit[],f:VisitFilters){
 const q=(f.query||'').trim().toLowerCase();
 return visits.filter(v=>{
  if(f.worker!=='all'&&v.personId!==f.worker)return false;
  if(f.project!=='all'&&v.projectId!==f.project)return false;
  if(f.status!=='all'&&v.status!==f.status)return false;
  const day=localDate(v.start);
  if(f.from&&day<f.from)return false;
  if(f.to&&day>f.to)return false;
  if(q&&!`${v.personName} ${v.place} ${v.notes} ${PURPOSE_LABELS[v.purpose]}`.toLowerCase().includes(q))return false;
  return true;
 });
}
export const sortVisits=(visits:SiteVisit[])=>[...visits].sort((a,b)=>b.start.localeCompare(a.start));

/** Seconds of approved site visits per group key (person, project or local day); same grouping as the Hours report. */
export function siteSecondsBy(visits:SiteVisit[],group:'person'|'project'|'day'){
 const totals:Record<string,number>={};
 for(const v of visits){
  if(v.status!=='approved')continue;
  const key=group==='person'?v.personId:group==='project'?v.projectId:localDate(v.start);
  totals[key]=(totals[key]||0)+Math.max(0,v.durationSeconds||0);
 }
 return totals;
}

export function filterExpenses(expenses:Expense[],status:'all'|ApprovalStatus){return status==='all'?expenses:expenses.filter(e=>e.status===status)}
export const pendingTotal=(expenses:Expense[])=>expenses.filter(e=>e.status==='pending').reduce((n,e)=>n+e.amountPaise,0);

/** A reject reason is required and the server caps it at 300 characters. */
export function validateReason(reason:string){const text=reason.trim();if(!text)return 'Enter a reason so the submitter knows what to fix.';if(text.length>300)return 'Keep the reason under 300 characters.';return ''}

export function telegramSummary(t:PersonTelegram|null|undefined){
 if(!t||!t.linked)return {linked:false,text:'Not linked'};
 const who=t.username?`@${t.username.replace(/^@/,'')}`:'Telegram';
 const seen=t.lastSeenAt?` · last seen ${formatDate(t.lastSeenAt)} ${formatTime(t.lastSeenAt)}`:' · not seen yet';
 return {linked:true,text:`Linked ${who}${seen}`};
}
/** Mirror of the server rule: admins for everyone, managers for workers on their projects. */
export function canManageTelegram(user:Person,person:Person,projects:Project[]){
 if(!person.enabled)return false;
 if((user.role==='admin'||!!user.canAdminister))return true;
 if(user.role!=='manager')return false;
 return person.role==='worker'&&projects.some(p=>p.managerIds.includes(user.id)&&p.memberIds.includes(person.id));
}
/** People page rows: admins see everyone; managers (read-only) see the workers on the projects they manage. */
export function peopleFor(user:Person,people:Person[],projects:Project[]){
 if((user.role==='admin'||!!user.canAdminister))return people;
 if(user.role!=='manager')return [];
 const mine=projects.filter(p=>p.managerIds.includes(user.id));
 return people.filter(p=>p.role==='worker'&&mine.some(pr=>pr.memberIds.includes(p.id)));
}
/** One-time link code expiry, e.g. "Expires 22 Oct 2026, 09:30". */
export const expiryText=(iso:string)=>`${formatDate(iso)}, ${formatTime(iso)}`;
