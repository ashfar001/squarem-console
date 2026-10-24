export type {Workspace,FinanceRow,FinanceProject,FinanceSummary,FinanceMonth,AuthSession} from '../contracts';
export type FieldErrors=Record<string,string>;
export interface LoginResponse {token:string;expires_at:string;user:Record<string,unknown>}
export interface PersonInput {name:string;email:string;username:string;role:'worker'|'manager'|'admin';designation?:string;employeeId?:string;password?:string;pin?:string;color?:string;adminAccessEnabled?:boolean;adminAccessUntil?:string|null}
export interface PersonPatch {name?:string;email?:string;designation?:string;color?:string;enabled?:boolean;password?:string;pin?:string;adminAccessEnabled?:boolean;adminAccessUntil?:string|null}
export interface UploadInput {projectId:string;folder:string;name:string;note:string;file:File}
