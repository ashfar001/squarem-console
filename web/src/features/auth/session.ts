import type {AuthSession} from '../../contracts';
export {SESSION_KEY} from '../../api/client';
/** True while the server-issued expiry (no sliding) has not passed. */
export function sessionValid(session:AuthSession|null,now=Date.now()){if(!session)return false;const end=Date.parse(session.expiresAt);return Number.isFinite(end)&&now<end}
export function safeReturn(path:string|null){return path?.startsWith('/')&&!path.startsWith('//')&&!path.startsWith('/login')?path:'/'}
