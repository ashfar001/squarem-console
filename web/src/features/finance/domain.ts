import type {FinanceMonth,FinanceSummary,Invoice,Payment} from '../../contracts';
export function invoiceBalance(invoice:Invoice,payments:Payment[]){return invoice.amountPaise-payments.filter(p=>p.invoiceId===invoice.id).reduce((n,p)=>n+p.amountPaise,0)}
export function invoiceStatus(invoice:Invoice,payments:Payment[],today:string){if(invoice.state!=='sent')return invoice.state;const balance=invoiceBalance(invoice,payments);return balance<=0?'paid':invoice.dueDate<today?'overdue':balance<invoice.amountPaise?'partly_paid':'sent'}
/** A blank number is allowed: the server numbers the invoice. */
export function validateInvoice(invoice:Invoice,all:Invoice[]){const number=invoice.number.trim().toLowerCase();if(number&&all.some(i=>i.id!==invoice.id&&i.number.toLowerCase()===number))return 'Enter a unique invoice number.';if(!invoice.issueDate||invoice.dueDate<invoice.issueDate)return 'Due date must be on or after issue date.';if(!Number.isSafeInteger(invoice.amountPaise)||invoice.amountPaise<=0)return 'Enter a positive amount.';return ''}
export function validatePayment(payment:Payment,invoice:Invoice,payments:Payment[],today:string){if(invoice.state!=='sent')return 'Only sent invoices accept payments.';if(!payment.date||payment.date>today)return 'Payment date cannot be in the future.';if(!Number.isSafeInteger(payment.amountPaise)||payment.amountPaise<=0||payment.amountPaise>invoiceBalance(invoice,payments))return 'Amount must be positive and no more than outstanding.';return ''}
export interface FinanceTotals {labourPaise:number;expensePaise:number;cost:number;invoiced:number;received:number;owed:number;overdue:number;profit:number;margin:number|null;budget:number;incomplete:boolean;pendingPaise:number;pendingCount:number}
/** Sum the server's per-project finance rows for the chosen projects. Labour is never recomputed in the browser. */
export function financeTotals(finance:FinanceSummary,projectIds:Set<string>):FinanceTotals{
 const rows=finance.projects.filter(p=>projectIds.has(p.id));
 const sum=(pick:(r:FinanceSummary['projects'][number])=>number)=>rows.reduce((n,r)=>n+pick(r),0);
 const invoiced=sum(r=>r.invoicedPaise),profit=sum(r=>r.profitPaise);
 return {labourPaise:sum(r=>r.labourPaise),expensePaise:sum(r=>r.expensesPaise),cost:sum(r=>r.costPaise),invoiced,received:sum(r=>r.receivedPaise),owed:sum(r=>r.outstandingPaise),overdue:sum(r=>r.overduePaise),profit,margin:invoiced?profit/invoiced:null,budget:sum(r=>r.budgetPaise),incomplete:rows.some(r=>r.labourIncomplete),pendingPaise:sum(r=>r.pendingExpensesPaise||0),pendingCount:sum(r=>r.pendingExpensesCount||0)};
}
/** Last `count` calendar months (YYYY-MM) ending with the month of `today`. */
export function lastMonths(today:string,count=6){const [y,m]=today.split('-').map(Number);return Array.from({length:count},(_,i)=>{const d=new Date(Date.UTC(y,m-1-(count-1-i),1));return `${d.getUTCFullYear()}-${String(d.getUTCMonth()+1).padStart(2,'0')}`})}
/** Sum the server's monthly series of the chosen projects: cost = labour + expenses, revenue = invoiced. */
export function monthlySeries(finance:FinanceSummary,projectIds:Set<string>){
 const byMonth=new Map<string,FinanceMonth>();
 for(const p of finance.projects){if(!projectIds.has(p.id))continue;for(const m of p.byMonth||[]){const t=byMonth.get(m.month)||{month:m.month,labourPaise:0,expensesPaise:0,invoicedPaise:0,receivedPaise:0};t.labourPaise+=m.labourPaise;t.expensesPaise+=m.expensesPaise;t.invoicedPaise+=m.invoicedPaise;t.receivedPaise+=m.receivedPaise;byMonth.set(m.month,t)}}
 return [...byMonth.values()].sort((a,b)=>a.month.localeCompare(b.month)).map(m=>({...m,cost:m.labourPaise+m.expensesPaise,revenue:m.invoicedPaise,label:new Date(m.month+'-01T00:00:00Z').toLocaleString('en',{month:'short',year:'2-digit',timeZone:'UTC'})}));
}
/** Client check of a finance range before asking the server: both dates, from ≤ to, at most 366 days inclusive. */
export function validateRange(from:string,to:string){if(!/^\d{4}-\d{2}-\d{2}$/.test(from)||!/^\d{4}-\d{2}-\d{2}$/.test(to))return 'Choose both dates.';if(to<from)return 'The end date must not be before the start date.';const days=(Date.parse(to+'T00:00:00Z')-Date.parse(from+'T00:00:00Z'))/86400000+1;if(days>366)return 'Choose a range of at most 366 days.';return ''}
