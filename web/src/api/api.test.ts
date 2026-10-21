import {afterEach,beforeEach,describe,expect,it,vi} from 'vitest';
import {ApiError,errorText,readSession,request,setUnauthorizedHandler,writeSession,SESSION_KEY} from './client';
import {getWorkspaceState,refreshWorkspace,resetWorkspace} from './store';
import * as actions from './actions';
import {makeWorkspace} from '../test/fixture';
const memory=new Map<string,string>();
const json=(status:number,body:unknown)=>new Response(JSON.stringify(body),{status,headers:{'Content-Type':'application/json'}});
let fetchMock:ReturnType<typeof vi.fn>;
beforeEach(()=>{memory.clear();vi.stubGlobal('localStorage',{getItem:(k:string)=>memory.get(k)??null,setItem:(k:string,v:string)=>{memory.set(k,v)},removeItem:(k:string)=>{memory.delete(k)}});fetchMock=vi.fn();vi.stubGlobal('fetch',fetchMock);resetWorkspace();writeSession({token:'abc',expiresAt:'2099-01-01T00:00:00Z',user:{}})});
afterEach(()=>{vi.unstubAllGlobals();setUnauthorizedHandler(()=>{})});
describe('api client',()=>{
 it('sends the token header and parses JSON',async()=>{fetchMock.mockResolvedValue(json(200,{ok:1}));expect(await request('/api/x')).toEqual({ok:1});const [,init]=fetchMock.mock.calls[0];expect(init.headers.Authorization).toBe('Token abc')});
 it('maps error responses to ApiError with detail and field errors',async()=>{fetchMock.mockResolvedValue(json(400,{detail:'Fix the form.',errors:{number:'Enter a unique invoice number.'}}));const error=await request('/api/x').catch(e=>e) as ApiError;expect(error).toBeInstanceOf(ApiError);expect(error.status).toBe(400);expect(error.detail).toBe('Fix the form.');expect(error.errors.number).toContain('unique');expect(errorText(error)).toContain('unique')});
 it('reports an unreachable server as status 0',async()=>{fetchMock.mockRejectedValue(new TypeError('network'));const error=await request('/api/x').catch(e=>e) as ApiError;expect(error.status).toBe(0);expect(error.detail).toContain('Cannot reach')});
 it('calls the 401 handler when a token was sent, but not for the login call',async()=>{const handler=vi.fn();setUnauthorizedHandler(handler);fetchMock.mockResolvedValue(json(401,{detail:'Invalid credentials'}));await request('/api/x').catch(()=>{});expect(handler).toHaveBeenCalledTimes(1);memory.delete(SESSION_KEY);await request('/api/auth/login',{method:'POST',json:{},auth:false}).catch(()=>{});expect(handler).toHaveBeenCalledTimes(1)});
 it('tolerates unavailable storage',()=>{vi.stubGlobal('localStorage',{getItem:()=>{throw new Error('blocked')},setItem:()=>{throw new Error('blocked')},removeItem:()=>{}});expect(readSession()).toBeNull();expect(()=>writeSession({token:'t',expiresAt:'x',user:{}})).not.toThrow()});
});
describe('workspace store',()=>{
 it('loads the bootstrap read model',async()=>{fetchMock.mockResolvedValue(json(200,makeWorkspace()));await refreshWorkspace();const s=getWorkspaceState();expect(fetchMock.mock.calls[0][0]).toBe('/api/app/bootstrap');expect(s.data?.projects).toHaveLength(2);expect(s.loading).toBe(false);expect(s.error).toBe('')});
 it('keeps the last data and exposes the message when a refresh fails',async()=>{fetchMock.mockResolvedValueOnce(json(200,makeWorkspace()));await refreshWorkspace();fetchMock.mockRejectedValueOnce(new TypeError('down'));await refreshWorkspace();expect(getWorkspaceState().data).not.toBeNull();expect(getWorkspaceState().error).toContain('Cannot reach')});
 it('clears the session on 401 during bootstrap',async()=>{const handler=vi.fn();setUnauthorizedHandler(handler);fetchMock.mockResolvedValue(json(401,{detail:'Token expired'}));await refreshWorkspace();expect(handler).toHaveBeenCalled();expect(getWorkspaceState().data).toBeNull()});
 it('collapses concurrent refreshes into one request',async()=>{fetchMock.mockResolvedValue(json(200,makeWorkspace()));await Promise.all([refreshWorkspace(),refreshWorkspace()]);expect(fetchMock).toHaveBeenCalledTimes(1)});
});
describe('actions then refresh',()=>{
 it('posts the saved entity and a following refresh reads the new state',async()=>{const ws=makeWorkspace();fetchMock.mockResolvedValueOnce(json(201,{id:'9',invoiceId:'1',date:'2026-10-19',amountPaise:1000,method:'UPI',reference:''})).mockResolvedValueOnce(json(200,{...ws,payments:[...ws.payments,{id:'9',invoiceId:'1',date:'2026-10-19',amountPaise:1000,method:'UPI',reference:''}]}));const saved=await actions.createPayment({invoiceId:'1',date:'2026-10-19',amountPaise:1000,method:'UPI',reference:''});await refreshWorkspace();expect(saved.id).toBe('9');expect(fetchMock.mock.calls[0][0]).toBe('/api/app/payments');expect(fetchMock.mock.calls[0][1].method).toBe('POST');expect(getWorkspaceState().data?.payments).toHaveLength(2)});
 it('sends a receipt as multipart and a plain expense as JSON',async()=>{fetchMock.mockImplementation(async()=>json(201,{id:'1'}));const base={projectId:'1',date:'2026-10-19',category:'travel' as const,amountPaise:100,supplier:'S',description:'D'};await actions.createExpense(base);expect(fetchMock.mock.calls[0][1].headers['Content-Type']).toBe('application/json');await actions.createExpense(base,new File(['x'],'r.pdf',{type:'application/pdf'}));expect(fetchMock.mock.calls[1][1].body).toBeInstanceOf(FormData);expect(fetchMock.mock.calls[1][1].headers['Content-Type']).toBeUndefined()});
 it('explains bare 404 and 403 answers',()=>{expect(errorText(new ApiError(404,'Not found.'))).toMatch(/no longer available/);expect(errorText(new ApiError(403,'You do not have permission to perform this action.'))).toMatch(/^Not allowed: /)});
 it('surfaces server business-rule errors from an action',async()=>{fetchMock.mockResolvedValue(json(409,{detail:'Only sent invoices accept payments.',errors:{}}));const error=await actions.createPayment({invoiceId:'1',date:'2026-10-19',amountPaise:1,method:'bank',reference:''}).catch(e=>e) as ApiError;expect(error.status).toBe(409);expect(errorText(error)).toBe('Only sent invoices accept payments.')});
});
describe('plan 06 actions',()=>{
 const calls=()=>fetchMock.mock.calls.map(c=>[c[0],c[1].method,c[1].body]);
 it('approves and rejects expenses and visits on the right endpoints',async()=>{
  fetchMock.mockImplementation(async()=>json(200,{id:'1',status:'approved',already:false}));
  await actions.approveExpense('1');await actions.rejectExpense('1','Blurry bill');await actions.approveVisit('3');await actions.rejectVisit('3','Wrong site');
  expect(calls()).toEqual([['/api/app/expenses/1/approve','POST','{}'],['/api/app/expenses/1/reject','POST','{"reason":"Blurry bill"}'],['/api/app/site-visits/3/approve','POST','{}'],['/api/app/site-visits/3/reject','POST','{"reason":"Wrong site"}']]);
 });
 it('returns the already flag when someone decided first',async()=>{fetchMock.mockResolvedValue(json(200,{id:'1',status:'approved',decidedByName:'Ada',already:true}));const r=await actions.approveExpense('1');expect(r.already).toBe(true)});
 it('surfaces 409 and 400 decision errors',async()=>{
  fetchMock.mockResolvedValueOnce(json(409,{detail:'You cannot decide your own submission.'}));
  expect(errorText(await actions.approveExpense('1').catch(e=>e))).toBe('You cannot decide your own submission.');
  fetchMock.mockResolvedValueOnce(json(400,{detail:'A reason is required.',errors:{reason:'Enter a reason.'}}));
  expect(errorText(await actions.rejectExpense('1','').catch(e=>e))).toContain('Enter a reason.');
 });
 it('creates, unlinks and tests telegram',async()=>{
  fetchMock.mockResolvedValueOnce(json(201,{code:'K7MQ2XRA',expiresAt:'2026-10-22T00:00:00Z',link:null})).mockResolvedValueOnce(json(200,{unlinked:true})).mockResolvedValueOnce(json(201,{queued:true,outboxId:'1',configured:false}));
  expect((await actions.createTelegramCode('7')).code).toBe('K7MQ2XRA');
  expect((await actions.unlinkTelegram('7')).unlinked).toBe(true);
  expect((await actions.sendTelegramTest()).queued).toBe(true);
  expect(calls().map(c=>c.slice(0,2))).toEqual([['/api/app/people/7/telegram-code','POST'],['/api/app/people/7/telegram','DELETE'],['/api/app/telegram/test','POST']]);
 });
 it('fetches a visit photo with the token as a blob',async()=>{fetchMock.mockResolvedValue(new Response('img',{status:200,headers:{'Content-Type':'image/jpeg'}}));const blob=await actions.downloadVisitPhoto('/api/app/site-visits/photos/5/download');expect(blob.size).toBe(3);expect(fetchMock.mock.calls[0][1].headers.Authorization).toBe('Token abc')});
});
