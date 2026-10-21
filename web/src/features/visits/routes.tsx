import { useEffect, useMemo, useState } from 'react';
import { CheckCircle2, Clock3, Download, ImageOff, MapPin, Search, TriangleAlert } from 'lucide-react';
import type { FeaturePageProps, Person, SiteVisit, SiteVisitPhoto } from '../../contracts';
import { actions, errorText, refreshWorkspace, useData, usePolling } from '../../api';
import { Avatar, Badge, Button, EmptyState, Modal, PageHeader, RejectDialog, StatCard, alreadyText, duration, exportXlsx, formatDate, formatTime, hours, localDate } from '../../shared';
import { NO_FILTERS, PURPOSE_LABELS, STATUS_LABELS, canDecideVisit, filterVisits, hasCoordinates, mapsUrl, sortVisits, statusTone, type VisitFilters } from './model';
import './styles.css';

function Photo({photo,label}:{photo:SiteVisitPhoto;label:string}){
 const [src,setSrc]=useState('');const [failed,setFailed]=useState(false);
 useEffect(()=>{
  let live=true;let objectUrl='';
  actions.downloadVisitPhoto(photo.url).then(blob=>{if(!live)return;objectUrl=URL.createObjectURL(blob);setSrc(objectUrl)},()=>{if(live)setFailed(true)});
  return()=>{live=false;if(objectUrl)URL.revokeObjectURL(objectUrl)};
 },[photo.url]);
 if(failed)return <span className="vis-photo" title="Photo could not be loaded"><ImageOff size={18}/></span>;
 return <button type="button" className="vis-photo" aria-label={`Open ${label}`} onClick={()=>{void actions.viewReceipt(photo.url).catch(()=>setFailed(true))}}>{src?<img src={src} alt={label}/>:'Loading…'}</button>;
}

const timeRange=(v:SiteVisit)=>`${formatTime(v.start)} – ${v.end?formatTime(v.end):'in progress'}`;
const placeOf=(v:SiteVisit)=>hasCoordinates(v)?<a className="vis-map" href={mapsUrl(v.latitude as number,v.longitude as number)} target="_blank" rel="noopener noreferrer" onClick={e=>e.stopPropagation()}><MapPin size={13}/>{v.place||'Map'}</a>:<>{v.place||'—'}</>;

export default function SiteVisits({user}:FeaturePageProps){
 usePolling();
 const data=useData();
 const [filters,setFilters]=useState<VisitFilters>(NO_FILTERS);
 const [selectedId,setSelectedId]=useState('');
 const [rejecting,setRejecting]=useState<SiteVisit|null>(null);
 const [notice,setNotice]=useState('');const [problem,setProblem]=useState('');const [busy,setBusy]=useState('');
 const set=(change:Partial<VisitFilters>)=>setFilters(f=>({...f,...change}));
 const rows=useMemo(()=>sortVisits(filterVisits(data.siteVisits||[],filters)),[data.siteVisits,filters]);
 if(user.role==='worker')return <EmptyState title="Manager access required" description="Site visits are reviewed by project managers and administrators."/>;
 const workers=data.people.filter(p=>p.role==='worker');
 const projectName=(id:string)=>data.projects.find(p=>p.id===id)?.name||'Project';
 const person=(id:string):Person|undefined=>data.people.find(p=>p.id===id);
 const selected=(data.siteVisits||[]).find(v=>v.id===selectedId)||null;
 const pending=(data.siteVisits||[]).filter(v=>v.status==='pending').length;
 const flagged=rows.filter(v=>v.needsReview).length;
 const approvedSecs=rows.filter(v=>v.status==='approved').reduce((n,v)=>n+v.durationSeconds,0);
 const decide=async(v:SiteVisit,work:()=>Promise<Awaited<ReturnType<typeof actions.approveVisit>>>)=>{
  setProblem('');setNotice('');setBusy(v.id);
  try{const result=await work();await refreshWorkspace();setNotice(result.already?alreadyText('Visit',result):`Visit ${result.status}.`)}
  catch(e){setProblem(errorText(e));await refreshWorkspace()}
  finally{setBusy('')}
 };
 const approve=(v:SiteVisit)=>{void decide(v,()=>actions.approveVisit(v.id))};
 const reject=async(v:SiteVisit,reason:string)=>{
  const result=await actions.rejectVisit(v.id,reason);
  await refreshWorkspace();setRejecting(null);setNotice(result.already?alreadyText('Visit',result):'Visit rejected.');
 };
 const exportRows=()=>exportXlsx(rows.map(v=>({Worker:v.personName,Project:projectName(v.projectId),Purpose:PURPOSE_LABELS[v.purpose],Date:localDate(v.start),Start:formatTime(v.start),End:v.end?formatTime(v.end):'',Hours:+(v.durationSeconds/3600).toFixed(2),Place:v.place,Latitude:v.latitude??'',Longitude:v.longitude??'',Status:STATUS_LABELS[v.status],'Needs review':v.needsReview?'Yes':'No',Photos:v.photoCount,Notes:v.notes,'Decided by':v.decidedByName,'Reject reason':v.rejectReason})),'squarem-site-visits');
 const actionsFor=(v:SiteVisit)=>canDecideVisit(user,data.projects,v)?<div className="vis-actions" onClick={e=>e.stopPropagation()}><Button variant="secondary" disabled={busy===v.id} onClick={()=>approve(v)}><CheckCircle2 size={14}/>Approve</Button><Button variant="ghost" disabled={busy===v.id} onClick={()=>setRejecting(v)}>Reject</Button></div>:null;
 return <>
  <PageHeader eyebrow="WORKSPACE / WORK" title="Site visits" description="Visits logged by the team from Telegram, with photos and location." actions={<Button variant="secondary" onClick={exportRows} disabled={!rows.length}><Download size={16}/> Export XLSX</Button>}/>
  {notice&&<div role="status" className="vis-notice">{notice}</div>}
  {problem&&<p role="alert" className="error-message">{problem}</p>}
  <div className="metrics-grid vis-metrics">
   <StatCard label="Pending approval" value={pending} detail="Waiting for a decision" icon={<Clock3 size={17}/>}/>
   <StatCard label="Visits shown" value={rows.length} detail="Matching the filters" icon={<MapPin size={17}/>}/>
   <StatCard label="Approved hours" value={hours(approvedSecs)} detail="In the visits shown" icon={<CheckCircle2 size={17}/>}/>
   <StatCard label="Needs review" value={flagged} detail="Closed automatically after 14 h" icon={<TriangleAlert size={17}/>}/>
  </div>
  <section className="panel">
   <div className="vis-toolbar">
    <div className="search-field"><Search size={16}/><input aria-label="Search site visits" placeholder="Search worker, place or notes…" value={filters.query} onChange={e=>set({query:e.target.value})}/></div>
    <select aria-label="Filter by worker" value={filters.worker} onChange={e=>set({worker:e.target.value})}><option value="all">All workers</option>{workers.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</select>
    <select aria-label="Filter by project" value={filters.project} onChange={e=>set({project:e.target.value})}><option value="all">All projects</option>{data.projects.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</select>
    <select aria-label="Filter by status" value={filters.status} onChange={e=>set({status:e.target.value as VisitFilters['status']})}><option value="all">All statuses</option>{(['pending','approved','rejected','open'] as const).map(s=><option key={s} value={s}>{STATUS_LABELS[s]}</option>)}</select>
    <div className="vis-dates"><input type="date" aria-label="From date" value={filters.from} max={filters.to||undefined} onChange={e=>set({from:e.target.value})}/>–<input type="date" aria-label="To date" value={filters.to} min={filters.from||undefined} onChange={e=>set({to:e.target.value})}/></div>
    {(filters.worker!=='all'||filters.project!=='all'||filters.status!=='all'||filters.from||filters.to||filters.query)&&<Button variant="ghost" onClick={()=>setFilters(NO_FILTERS)}>Clear</Button>}
   </div>
   <div className="table-wrap"><table><thead><tr><th>Worker</th><th>Project</th><th>Purpose</th><th>When</th><th>Duration</th><th>Place</th><th>Status</th><th>Photos</th><th style={{textAlign:'right'}}>Actions</th></tr></thead>
    <tbody>{rows.map(v=><tr key={v.id} className="vis-row" onClick={()=>setSelectedId(v.id)}>
     <td><div className="vis-person"><Avatar name={v.personName} color={person(v.personId)?.color}/><div><strong>{v.personName}</strong></div></div></td>
     <td>{projectName(v.projectId)}</td>
     <td>{PURPOSE_LABELS[v.purpose]}</td>
     <td>{formatDate(v.start)}<small className="vis-sub">{timeRange(v)}</small></td>
     <td>{v.end?duration(v.durationSeconds):'—'}</td>
     <td>{placeOf(v)}</td>
     <td><div className="vis-badges"><Badge tone={statusTone(v.status)}>{STATUS_LABELS[v.status]}</Badge>{v.needsReview&&<Badge tone="warning">Needs review</Badge>}</div></td>
     <td>{v.photoCount}</td>
     <td>{actionsFor(v)}</td>
    </tr>)}</tbody></table></div>
   {rows.length===0&&<EmptyState title="No site visits found" description={(data.siteVisits||[]).length?'Try different filters.':'Visits logged from Telegram will appear here.'}/>}
  </section>
  {selected&&<Modal title="Site visit" onClose={()=>setSelectedId('')} footer={actionsFor(selected)||<Button variant="secondary" onClick={()=>setSelectedId('')}>Close</Button>}>
   <div className="vis-detail">
    <div className="vis-person"><Avatar name={selected.personName} color={person(selected.personId)?.color} size={44}/><div><strong>{selected.personName}</strong><small className="vis-sub">{projectName(selected.projectId)}</small></div></div>
    <div className="vis-badges"><Badge tone={statusTone(selected.status)}>{STATUS_LABELS[selected.status]}</Badge>{selected.needsReview&&<Badge tone="warning">Needs review</Badge>}</div>
    {selected.needsReview&&<p className="vis-warn">This visit was left open and closed by the system after 14 hours. Check the times before approving.</p>}
    <dl>
     <dt>Purpose</dt><dd>{PURPOSE_LABELS[selected.purpose]}</dd>
     <dt>Date</dt><dd>{formatDate(selected.start)}</dd>
     <dt>Time</dt><dd>{timeRange(selected)}</dd>
     <dt>Duration</dt><dd>{selected.end?duration(selected.durationSeconds):'In progress'}</dd>
     <dt>Place</dt><dd>{placeOf(selected)}</dd>
     <dt>Notes</dt><dd>{selected.notes||'No notes'}</dd>
     {selected.decidedByName&&<><dt>Decided by</dt><dd>{selected.decidedByName}{selected.decidedAt?`, ${formatDate(selected.decidedAt)}`:''}</dd></>}
    </dl>
    {selected.rejectReason&&<p className="vis-reject">Rejected: {selected.rejectReason}</p>}
    <div><strong>Photos ({selected.photoCount})</strong>{selected.photos.length?<div className="vis-photos">{selected.photos.map((ph,i)=><Photo key={ph.id} photo={ph} label={`Visit photo ${i+1}`}/>)}</div>:<small className="vis-sub">No photos attached.</small>}</div>
   </div>
  </Modal>}
  {rejecting&&<RejectDialog title="Reject site visit" subject={`Reject ${rejecting.personName}'s visit on ${formatDate(rejecting.start)}? They will see the reason in Telegram.`} onConfirm={reason=>reject(rejecting,reason)} onClose={()=>setRejecting(null)}/>}
 </>;
}
