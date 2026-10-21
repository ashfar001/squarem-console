import type {AuthSession} from '../contracts';
import type {FieldErrors} from './types';
export const SESSION_KEY='squarem-session';
export class ApiError extends Error {
 status:number;detail:string;errors:FieldErrors;
 constructor(status:number,detail:string,errors:FieldErrors={}){super(detail);this.name='ApiError';this.status=status;this.detail=detail;this.errors=errors}
}
/** The message to show in a form: the server detail plus any field messages. */
export function errorText(error:unknown){
 if(error instanceof ApiError&&error.status===404&&/^not found\.?$/i.test(error.detail))return 'Not found: this record is no longer available to your account. Reload to see the current data.';
 if(error instanceof ApiError&&error.status===403&&/permission/i.test(error.detail))return `Not allowed: ${error.detail}`;
 if(error instanceof ApiError){const fields=Object.values(error.errors);return fields.length&&!fields.includes(error.detail)?`${error.detail} ${fields.join(' ')}`.trim():error.detail}
 return error instanceof Error?error.message:'Something went wrong.';
}
export function readSession():AuthSession|null{try{const raw=localStorage.getItem(SESSION_KEY);if(!raw)return null;const s=JSON.parse(raw) as AuthSession;return s&&typeof s.token==='string'&&typeof s.expiresAt==='string'?s:null}catch{return null}}
export function writeSession(session:AuthSession){try{localStorage.setItem(SESSION_KEY,JSON.stringify(session))}catch{/* storage unavailable */}}
export function clearSession(){try{localStorage.removeItem(SESSION_KEY)}catch{/* storage unavailable */}}
let onUnauthorized:()=>void=()=>{clearSession();if(typeof location!=='undefined'&&location.pathname!=='/login')location.assign('/login')};
/** The auth provider registers how a 401 is handled (clear session, go to /login). */
export function setUnauthorizedHandler(fn:()=>void){onUnauthorized=fn}
interface Options {method?:string;json?:unknown;form?:FormData;auth?:boolean;signal?:AbortSignal}
async function send(path:string,{method='GET',json,form,auth=true,signal}:Options={}){
 const headers:Record<string,string>={Accept:'application/json'};
 const token=auth?readSession()?.token:undefined;
 if(token)headers.Authorization=`Token ${token}`;
 let body:BodyInit|undefined;
 if(form)body=form;else if(json!==undefined){headers['Content-Type']='application/json';body=JSON.stringify(json)}
 let response:Response;
 try{response=await fetch(path,{method,headers,body,signal})}catch(error){if((error as Error).name==='AbortError')throw error;throw new ApiError(0,'Cannot reach the server. Check your connection and try again.')}
 if(response.status===401&&token){onUnauthorized()}
 if(!response.ok)throw await toError(response);
 return response;
}
async function toError(response:Response){
 let detail=`Request failed (${response.status}).`;let errors:FieldErrors={};
 try{const data=await response.json() as {detail?:unknown;errors?:unknown};if(typeof data.detail==='string')detail=data.detail;if(data.errors&&typeof data.errors==='object')errors=Object.fromEntries(Object.entries(data.errors as Record<string,unknown>).map(([k,v])=>[k,Array.isArray(v)?v.join(' '):String(v)]))}catch{/* not JSON */}
 if(response.status===401&&detail.startsWith('Request failed'))detail='Your session has ended. Sign in again.';
 return new ApiError(response.status,detail,errors);
}
export async function request<T>(path:string,options:Options={}):Promise<T>{
 const response=await send(path,options);
 if(response.status===204)return undefined as T;
 return await response.json() as T;
}
export const get=<T>(path:string,signal?:AbortSignal)=>request<T>(path,{signal});
export const post=<T>(path:string,json?:unknown,auth=true)=>request<T>(path,{method:'POST',json:json??{},auth});
export const put=<T>(path:string,json:unknown)=>request<T>(path,{method:'PUT',json});
export const patch=<T>(path:string,json:unknown)=>request<T>(path,{method:'PATCH',json});
export const del=<T>(path:string)=>request<T>(path,{method:'DELETE'});
export const postForm=<T>(path:string,form:FormData,method='POST')=>request<T>(path,{method,form});
/** Authenticated binary fetch for receipts and file versions. */
export async function fetchBlob(path:string){const response=await send(path);return {blob:await response.blob(),disposition:response.headers.get('Content-Disposition')||''}}
