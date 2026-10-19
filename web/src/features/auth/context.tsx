import {createContext,useContext,useState,useEffect,type ReactNode} from 'react';
import type {AuthSession,Person} from '../../contracts';
import {useDemoStore} from '../../data';
import {authenticate,SESSION_KEY,sessionValid} from './session';
interface AuthValue{user:Person|null;login:(username:string,password:string)=>void;logout:()=>void}
const Context=createContext<AuthValue|null>(null);
function stored(){try{return JSON.parse(localStorage.getItem(SESSION_KEY)||'null') as AuthSession|null}catch{return null}}
export function AuthProvider({children}:{children:ReactNode}){const data=useDemoStore();const [session,setSession]=useState<AuthSession|null>(stored);const [now,setNow]=useState(Date.now);useEffect(()=>{const id=setInterval(()=>setNow(Date.now()),10000);return()=>clearInterval(id)},[]);const person=data.people.find(p=>p.id===session?.personId);const user=sessionValid(session,now)&&person?.enabled&&person.role!=='worker'?person:null;function logout(){localStorage.removeItem(SESSION_KEY);setSession(null)}function login(username:string,password:string){const person=authenticate(data.people,username,password);const next={personId:person.id,signedInAt:Date.now()};localStorage.setItem(SESSION_KEY,JSON.stringify(next));setNow(Date.now());setSession(next)}return <Context.Provider value={{user,login,logout}}>{children}</Context.Provider>}
export function useAuth(){const value=useContext(Context);if(!value)throw new Error('useAuth requires AuthProvider');return value}
