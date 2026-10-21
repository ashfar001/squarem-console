import { describe, expect, it } from 'vitest';
import type { SiteVisit } from '../../contracts';
import { makeWorkspace } from '../../test/fixture';
import { NO_FILTERS, canDecide, canDecideExpense, canDecideVisit, canManageTelegram, filterExpenses, filterVisits, mapsUrl, pendingApprovals, peopleFor, siteSecondsBy, statusTone, telegramSummary, validateReason } from './model';

const visit=(over:Partial<SiteVisit>):SiteVisit=>({id:'1',personId:'4',personName:'Wes Worker',projectId:'1',purpose:'survey',start:'2026-10-19T04:00:00Z',end:'2026-10-19T06:00:00Z',durationSeconds:7200,latitude:12.9716,longitude:77.5946,place:'Site A',notes:'',status:'pending',source:'telegram',needsReview:false,decidedBy:'',decidedByName:'',decidedAt:null,rejectReason:'',photoCount:0,photos:[],...over});

describe('approval permissions',()=>{
 const ws=makeWorkspace();const [admin,mia,max,wes]=ws.people;
 it('lets admins and the project manager decide, never workers, other managers or the submitter',()=>{
  const p1=ws.projects[0];
  expect(canDecide(admin,p1,'4')).toBe(true);
  expect(canDecide(mia,p1,'4')).toBe(true);
  expect(canDecide(max,p1,'4')).toBe(false);
  expect(canDecide(wes,p1,'5')).toBe(false);
  expect(canDecide(mia,p1,'2')).toBe(false);
  expect(canDecide(admin,p1,'1')).toBe(false);
 });
 it('only offers pending items',()=>{
  const pending={...ws.expenses[0],status:'pending' as const,submittedBy:'4'};
  expect(canDecideExpense(mia,ws.projects,pending)).toBe(true);
  expect(canDecideExpense(mia,ws.projects,{...pending,status:'approved'})).toBe(false);
  expect(canDecideVisit(mia,ws.projects,visit({}))).toBe(true);
  expect(canDecideVisit(mia,ws.projects,visit({status:'open'}))).toBe(false);
  expect(canDecideVisit(max,ws.projects,visit({}))).toBe(false);
 });
 it('counts what this person can decide for the sidebar badge',()=>{
  const data={projects:ws.projects,expenses:[{...ws.expenses[0],status:'pending' as const,submittedBy:'4'},{...ws.expenses[0],id:'2',status:'pending' as const,projectId:'2',submittedBy:'6'}],siteVisits:[visit({}),visit({id:'2',projectId:'2'})]};
  expect(pendingApprovals(data,mia)).toEqual({expenses:1,visits:1,total:2});
  expect(pendingApprovals(data,admin).total).toBe(4);
  expect(pendingApprovals(data,wes).total).toBe(0);
 });
 it('mirrors the server rule for Telegram link codes',()=>{
  expect(canManageTelegram(admin,wes,ws.projects)).toBe(true);
  expect(canManageTelegram(mia,wes,ws.projects)).toBe(true);
  expect(canManageTelegram(mia,ws.people[5],ws.projects)).toBe(false);
  expect(canManageTelegram(mia,max,ws.projects)).toBe(false);
  expect(canManageTelegram(wes,wes,ws.projects)).toBe(false);
  expect(canManageTelegram(admin,{...wes,enabled:false},ws.projects)).toBe(false);
 });
 it('opens People read-only to managers for their own projects\' workers only',()=>{
  expect(peopleFor(admin,ws.people,ws.projects)).toHaveLength(ws.people.length);
  const mine=peopleFor(mia,ws.people,ws.projects);
  expect(mine.map(p=>p.id)).toContain(wes.id);
  expect(mine.every(p=>p.role==='worker'&&canManageTelegram(mia,p,ws.projects)||!p.enabled)).toBe(true);
  expect(mine.some(p=>p.id===ws.people[5].id)).toBe(false);
  expect(peopleFor(wes,ws.people,ws.projects)).toEqual([]);
 });
});

describe('visit filters and hours',()=>{
 const list=[visit({id:'1'}),visit({id:'2',personId:'5',personName:'Wendy Worker',status:'approved',start:'2026-10-20T04:00:00Z',projectId:'2'}),visit({id:'3',status:'approved',durationSeconds:3600})];
 it('filters by worker, project, status and local day range',()=>{
  expect(filterVisits(list,{...NO_FILTERS,worker:'5'}).map(v=>v.id)).toEqual(['2']);
  expect(filterVisits(list,{...NO_FILTERS,project:'1'}).map(v=>v.id)).toEqual(['1','3']);
  expect(filterVisits(list,{...NO_FILTERS,status:'approved'}).map(v=>v.id)).toEqual(['2','3']);
  expect(filterVisits(list,{...NO_FILTERS,from:'2026-10-20'}).map(v=>v.id)).toEqual(['2']);
  expect(filterVisits(list,{...NO_FILTERS,to:'2026-10-19'}).map(v=>v.id)).toEqual(['1','3']);
  expect(filterVisits(list,{...NO_FILTERS,query:'wendy'}).map(v=>v.id)).toEqual(['2']);
 });
 it('sums approved visit time per group and ignores the rest',()=>{
  expect(siteSecondsBy(list,'person')).toEqual({'5':7200,'4':3600});
  expect(siteSecondsBy(list,'project')).toEqual({'2':7200,'1':3600});
  expect(siteSecondsBy(list,'day')).toEqual({'2026-10-20':7200,'2026-10-19':3600});
 });
 it('builds a maps link and tones',()=>{
  expect(mapsUrl(12.9716,77.5946)).toBe('https://www.google.com/maps?q=12.9716,77.5946');
  expect([statusTone('pending'),statusTone('approved'),statusTone('rejected')]).toEqual(['warning','success','danger']);
 });
});

describe('expenses, reasons and telegram text',()=>{
 it('filters expenses by status',()=>{const e=makeWorkspace().expenses[0];const all=[e,{...e,id:'2',status:'pending' as const}];expect(filterExpenses(all,'all')).toHaveLength(2);expect(filterExpenses(all,'pending').map(x=>x.id)).toEqual(['2'])});
 it('requires a reject reason of at most 300 characters',()=>{expect(validateReason('  ')).toMatch(/reason/);expect(validateReason('x'.repeat(301))).toMatch(/300/);expect(validateReason('Blurry bill')).toBe('')});
 it('describes link state',()=>{
  expect(telegramSummary(null).text).toBe('Not linked');
  expect(telegramSummary({linked:false,username:'',lastSeenAt:null}).linked).toBe(false);
  expect(telegramSummary({linked:true,username:'ravi',lastSeenAt:null}).text).toBe('Linked @ravi · not seen yet');
  expect(telegramSummary({linked:true,username:'ravi',lastSeenAt:'2026-10-19T06:00:00Z'}).text).toMatch(/^Linked @ravi · last seen 19 Oct 2026/);
 });
});
