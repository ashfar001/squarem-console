import type {Alert,ExpenseInput,SiteVisit,TelegramCode,FinanceSummary,CostRate,Device,Expense,Invoice,Payment,Person,Project,ProjectFile,Task} from '../contracts';
import {del,fetchBlob,get,patch,post,postForm,put} from './client';
import type {PersonInput,PersonPatch,UploadInput} from './types';
const base='/api/app';
type Id=string;
// projects and tasks
export const createProject=(project:Project)=>{const rest:Partial<Project>={...project};delete rest.id;return post<Project>(`${base}/projects`,rest)};
export const saveProject=(project:Project)=>put<Project>(`${base}/projects/${project.id}`,project);
export const createTask=(task:{projectId:Id;name:string;allocatedSeconds:number;assigneeId:Id;status?:Task['status'];dueDate?:string})=>post<Task>(`${base}/tasks`,task);
export const updateTask=(id:Id,change:Partial<Pick<Task,'status'|'allocatedSeconds'|'assigneeId'|'dueDate'>>)=>patch<Task>(`${base}/tasks/${id}`,change);
// people, rates, devices
export const createPerson=(person:PersonInput)=>post<Person>(`${base}/people`,person);
export const updatePerson=(id:Id,change:PersonPatch)=>patch<Person>(`${base}/people/${id}`,change);
export const removePerson=(id:Id)=>del<void>(`${base}/people/${id}`);
export const createRate=(rate:{personId:Id;effectiveDate:string;hourlyPaise:number})=>post<CostRate>(`${base}/rates`,rate);
export const setDeviceStatus=(id:Id,status:'approved'|'blocked')=>patch<Device>(`${base}/devices/${id}`,{status});
// alerts
export const markAlertsRead=(ids:Id[])=>post<unknown>(`${base}/alerts/read`,{ids});
export const markAllAlertsRead=()=>post<unknown>(`${base}/alerts/read`,{all:true});
export const acknowledgeAlert=(id:Id)=>post<Alert>(`${base}/alerts/${id}/acknowledge`);
// finance
/** The bootstrap finance block for another date range (inclusive, at most 366 days). */
export const loadFinance=(from:string,to:string)=>get<FinanceSummary>(`${base}/finance?from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}`);
export function expenseBody(expense:ExpenseInput,receipt?:File|null){
 if(!receipt)return null;
 const form=new FormData();
 form.set('projectId',expense.projectId);form.set('date',expense.date);form.set('category',expense.category);form.set('amountPaise',String(expense.amountPaise));form.set('supplier',expense.supplier);form.set('description',expense.description);form.set('receipt',receipt);
 return form;
}
export function createExpense(expense:ExpenseInput,receipt?:File|null){const form=expenseBody(expense,receipt);return form?postForm<Expense>(`${base}/expenses`,form):post<Expense>(`${base}/expenses`,expense)}
export function saveExpense(id:Id,expense:ExpenseInput,receipt?:File|null){const form=expenseBody(expense,receipt);return form?postForm<Expense>(`${base}/expenses/${id}`,form,'PUT'):put<Expense>(`${base}/expenses/${id}`,expense)}
export const createInvoice=(invoice:Omit<Invoice,'id'|'state'>)=>post<Invoice>(`${base}/invoices`,{...invoice,state:'draft'});
export const saveInvoice=(invoice:Invoice)=>put<Invoice>(`${base}/invoices/${invoice.id}`,invoice);
export const sendInvoice=(id:Id)=>post<Invoice>(`${base}/invoices/${id}/send`);
export const cancelInvoice=(id:Id)=>post<Invoice>(`${base}/invoices/${id}/cancel`);
export const createPayment=(payment:Omit<Payment,'id'>)=>post<Payment>(`${base}/payments`,payment);
// files
export function uploadFile({projectId,folder,name,note,file}:UploadInput){const form=new FormData();form.set('project',projectId);form.set('folder',folder);form.set('name',name);form.set('note',note);form.set('file',file);return postForm<ProjectFile>(`${base}/files`,form)}
export const MAX_UPLOAD_BYTES=200*1024*1024;
function fileNameFrom(disposition:string,fallback:string){const star=/filename\*=UTF-8''([^;]+)/i.exec(disposition);if(star)try{return decodeURIComponent(star[1])}catch{/* fall through */}const plain=/filename="?([^";]+)"?/i.exec(disposition);return plain?plain[1]:fallback}
function save(blob:Blob,name:string){const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download=name;document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),10000)}
/** Download a file version with the token and save it under its original name. */
export async function downloadVersion(url:string,fallbackName:string){const {blob,disposition}=await fetchBlob(url);save(blob,fileNameFrom(disposition,fallbackName))}
/** Open an authenticated receipt in a new tab and revoke the blob URL afterwards. */
export async function viewReceipt(url:string){
 const tab=window.open('','_blank');
 try{const {blob}=await fetchBlob(url);const objectUrl=URL.createObjectURL(blob);if(tab)tab.location.href=objectUrl;else window.open(objectUrl,'_blank');setTimeout(()=>URL.revokeObjectURL(objectUrl),60000)}
 catch(error){tab?.close();throw error}
}
// approvals (plan 06): the server answers with the entity plus `already` when someone decided first
export type Decided<T>=T&{already:boolean};
export const approveExpense=(id:Id)=>post<Decided<Expense>>(`${base}/expenses/${id}/approve`);
export const rejectExpense=(id:Id,reason:string)=>post<Decided<Expense>>(`${base}/expenses/${id}/reject`,{reason});
export const approveVisit=(id:Id)=>post<Decided<SiteVisit>>(`${base}/site-visits/${id}/approve`);
export const rejectVisit=(id:Id,reason:string)=>post<Decided<SiteVisit>>(`${base}/site-visits/${id}/reject`,{reason});
/** The authenticated bytes of a site visit photo (thumbnails are shown from a blob URL). */
export async function downloadVisitPhoto(url:string){const {blob}=await fetchBlob(url);return blob}
// telegram
export const createTelegramCode=(personId:Id)=>post<TelegramCode>(`${base}/people/${personId}/telegram-code`);
export const unlinkTelegram=(personId:Id)=>del<{unlinked:boolean}>(`${base}/people/${personId}/telegram`);
export const sendTelegramTest=()=>post<{queued:boolean;outboxId:string;configured:boolean}>(`${base}/telegram/test`);
