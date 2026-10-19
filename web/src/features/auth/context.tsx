import {createContext,useCallback,useContext,useEffect,useState,type ReactNode} from 'react';
import type {AuthSession,Person} from '../../contracts';
import {ApiError,clearSession,getWorkspaceState,post,readSession,refreshWorkspace,resetWorkspace,setUnauthorizedHandler,useWorkspace,writeSession} from '../../api';
import type {LoginResponse} from '../../api/types';
import {sessionValid} from './session';
export type AuthStatus='anonymous'|'loading'|'error'|'ready';
interface AuthValue{user:Person|null;status:AuthStatus;error:string;login:(username:string,password:string)=>Promise<void>;logout:()=>Promise<void>;retry:()=>void}
const Context=createContext<AuthValue|null>(null);
function initial(){const s=readSession();if(s&&!sessionValid(s)){clearSession();return null}return s}
export function AuthProvider({children}:{children:ReactNode}){
 const [session,setSession]=useState<AuthSession|null>(initial);
 const {data,error}=useWorkspace();
 const end=useCallback(()=>{clearSession();setSession(null);resetWorkspace()},[]);
 useEffect(()=>{setUnauthorizedHandler(end)},[end]);
 // validate the stored session with the server on boot
 useEffect(()=>{if(session)void refreshWorkspace()},[session]);
 useEffect(()=>{if(!session)return;const id=setInterval(()=>{if(!sessionValid(session))end()},10000);return()=>clearInterval(id)},[session,end]);
 const login=useCallback(async(username:string,password:string)=>{
  const response=await post<LoginResponse>('/api/auth/login',{username:username.trim().toLowerCase(),password},false);
  const next:AuthSession={token:response.token,expiresAt:response.expires_at,user:response.user};
  writeSession(next);
  resetWorkspace();setSession(next);await refreshWorkspace();if(!getWorkspaceState().data){const message=getWorkspaceState().error||'Could not load the workspace.';end();throw new Error(message)}
 },[end]);
 const logout=useCallback(async()=>{try{await post('/api/auth/logout')}catch(e){if(!(e instanceof ApiError))throw e}end()},[end]);
 const status:AuthStatus=!session?'anonymous':data?'ready':error?'error':'loading';
 const user=status==='ready'&&data?data.user:null;
 return <Context.Provider value={{user,status,error,login,logout,retry:()=>{void refreshWorkspace()}}}>{children}</Context.Provider>
}
export function useAuth(){const value=useContext(Context);if(!value)throw new Error('useAuth requires AuthProvider');return value}
