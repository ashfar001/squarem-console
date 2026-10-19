import type { AuthSession, Person } from '../../contracts';
export const SESSION_KEY='squarem-session';
export const SESSION_DURATION=12*60*60*1000;
export function sessionValid(session:AuthSession|null,now=Date.now()){return !!session&&now>=session.signedInAt&&now-session.signedInAt<SESSION_DURATION}
export function authenticate(people:Person[],username:string,password:string):Person {const person=people.find(p=>p.username===username.trim().toLowerCase());if(!person||password!=='squarem123'||!person.enabled)throw new Error('Check your username and password.');if(person.role==='worker')throw new Error('Worker accounts use the PC agent. Sign in with an admin or manager account.');return person}
export function safeReturn(path:string|null){return path?.startsWith('/')&&!path.startsWith('//')&&!path.startsWith('/login')?path:'/'}
