export type Role='admin'|'manager'|'worker';
export interface Person {id:string; name:string; role:Role; email:string; username:string; employeeId:string; designation:string; initials:string; color:string; enabled:boolean; canAdminister?:boolean; adminAccessEnabled?:boolean; adminAccessUntil?:string|null; avatar?:string;telegram?:PersonTelegram|null}
export interface PersonTelegram {linked:boolean;username:string;lastSeenAt:string|null}
export type TaskStatus='todo'|'in_progress'|'completed'|'blocked';
export interface Task {id:string;projectId:string;name:string;status:TaskStatus;allocatedSeconds:number;assigneeId:string;dueDate:string}
export interface Project {id:string;code:string;name:string;client:string;location:string;type:string;status:'active'|'completed'|'on_hold';description:string;allocatedSeconds:number;budgetPaise:number;exhaustionPolicy:'warn'|'block';managerIds:string[];memberIds:string[];allocations:Record<string,number>;folders:string[];startDate:string;dueDate:string;progress:number;color:string}
export interface Session {id:string;personId:string;projectId:string;taskId:string;start:string;end:string|null;activeSeconds:number;idleSeconds:number;overtimeSeconds:number;breakSeconds:number;activity:'active'|'idle'|'offline';lunch:boolean;unexpectedEnd:boolean;app:string}
export interface Alert {id:string;projectId:string;personId:string;type:'agent_admin_exit'|'unexpected_session_end'|'allocation_exceeded';message:string;createdAt:string;read:boolean;acknowledged:boolean}
export interface FileVersion {id:string;number:number;uploaderId:string;createdAt:string;note:string;size:string;url:string}
export interface ProjectFile {id:string;projectId:string;folder:string;name:string;type:string;size:string;updatedAt:string;uploaderId:string;editingBy:string|null;versions:FileVersion[]}
export interface DailyReport {id:string;projectId:string;personId:string;date:string;summary:string;taskIds:string[];notes:string;hours:number}
export interface Device {id:string;personId:string;name:string;os:string;lastSeen:string;ip:string;status:'pending'|'approved'|'blocked'}
export interface CostRate {id:string;personId:string;effectiveDate:string;hourlyPaise:number}
export type ApprovalStatus='pending'|'approved'|'rejected';
export interface Expense {id:string;projectId:string;date:string;category:'travel'|'software'|'printing'|'subcontractor'|'equipment'|'fees'|'fuel'|'food'|'accommodation'|'materials'|'other';amountPaise:number;supplier:string;description:string;receipt?:string;status:ApprovalStatus;source:'web'|'telegram';submittedBy:string;submittedByName:string;decidedBy:string;decidedByName:string;decidedAt:string|null;rejectReason:string}
export type VisitPurpose='survey'|'site_review'|'meeting'|'other';
export type VisitStatus='open'|ApprovalStatus;
export interface SiteVisitPhoto {id:string;url:string;createdAt:string}
export interface SiteVisit {id:string;personId:string;personName:string;projectId:string;purpose:VisitPurpose;start:string;end:string|null;durationSeconds:number;latitude:number|null;longitude:number|null;place:string;notes:string;status:VisitStatus;source:'telegram'|'web';needsReview:boolean;decidedBy:string;decidedByName:string;decidedAt:string|null;rejectReason:string;photoCount:number;photos:SiteVisitPhoto[]}
export interface TelegramStatus {configured:boolean;botUsername:string;webhookSet:boolean;groupLinked:boolean;outbox:{queued:number;sent:number;failed:number}}
export interface TelegramCode {code:string;expiresAt:string;link:string|null}
export type ExpenseInput=Pick<Expense,'projectId'|'date'|'category'|'amountPaise'|'supplier'|'description'>;
export interface Invoice {id:string;projectId:string;number:string;issueDate:string;dueDate:string;amountPaise:number;state:'draft'|'sent'|'cancelled';description:string}
export interface Payment {id:string;invoiceId:string;date:string;amountPaise:number;method:'bank'|'cash'|'UPI'|'cheque';reference:string}
export interface DemoState {people:Person[];projects:Project[];tasks:Task[];sessions:Session[];alerts:Alert[];files:ProjectFile[];dailyReports:DailyReport[];devices:Device[];rates:CostRate[];expenses:Expense[];invoices:Invoice[];payments:Payment[]}
export interface FeaturePageProps {user:Person;projectId?:string}
export interface FinanceRow {budgetPaise:number;labourPaise:number;expensesPaise:number;costPaise:number;invoicedPaise:number;receivedPaise:number;outstandingPaise:number;overduePaise:number;profitPaise:number;marginPct:number|null;budgetUsedPct:number|null;labourIncomplete:boolean;pendingExpensesPaise?:number;pendingExpensesCount?:number}
/** One month of a project's finance (server-computed; managers get the monthly labour total only, never per-worker figures). */
export interface FinanceMonth {month:string;labourPaise:number;expensesPaise:number;invoicedPaise:number;receivedPaise:number}
export interface FinanceProject extends FinanceRow {id:string;code:string;name:string;client:string;byMonth?:FinanceMonth[]}
export interface FinanceSummary {from:string;to:string;totals:FinanceRow;projects:FinanceProject[]}
export interface Workspace extends DemoState {now:string;today:string;user:Person;finance:FinanceSummary;siteVisits:SiteVisit[];telegram?:TelegramStatus}
export interface AuthSession {token:string;expiresAt:string;user:Record<string,unknown>}
