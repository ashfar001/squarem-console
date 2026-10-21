import {describe,it,expect} from 'vitest';
import {financeTotals,invoiceBalance,invoiceStatus,lastMonths,monthlySeries,validateInvoice,validatePayment,validateRange} from './domain';
import type {Invoice,Payment} from '../../contracts';
import {makeWorkspace} from '../../test/fixture';
const TODAY='2026-10-19';
const invoice:Invoice={id:'i',projectId:'p',number:'INV-001',issueDate:'2026-10-01',dueDate:'2026-10-10',amountPaise:10000,state:'sent',description:'Design'};
const payment:Payment={id:'pay',invoiceId:'i',amountPaise:4000,date:'2026-10-10',method:'bank',reference:'REF'};
describe('finance from the server',()=>{
 it('sums the per-project rows the server computed',()=>{const f=makeWorkspace().finance;const all=financeTotals(f,new Set(['1','2']));expect(all.cost).toBe(600000);expect(all.invoiced).toBe(2000000);expect(all.owed).toBe(1200000);expect(all.margin).toBeCloseTo(0.7);expect(all.incomplete).toBe(true);const one=financeTotals(f,new Set(['1']));expect(one.labourPaise).toBe(100000);expect(one.expensePaise).toBe(200000);expect(one.incomplete).toBe(false)});
 it('handles empty selections without dividing by zero',()=>{const t=financeTotals(makeWorkspace().finance,new Set());expect(t.margin).toBeNull();expect(t.cost).toBe(0)});
 it('sums monthly series into cost (labour + expenses) and revenue for the chosen projects',()=>{const f=makeWorkspace().finance;f.projects[0].byMonth=[{month:'2026-09',labourPaise:100,expensesPaise:50,invoicedPaise:1000,receivedPaise:400},{month:'2026-10',labourPaise:10,expensesPaise:0,invoicedPaise:0,receivedPaise:0}];f.projects[1].byMonth=[{month:'2026-09',labourPaise:1,expensesPaise:2,invoicedPaise:3,receivedPaise:4}];const both=monthlySeries(f,new Set(['1','2']));expect(both.map(m=>m.month)).toEqual(['2026-09','2026-10']);expect(both[0].cost).toBe(153);expect(both[0].revenue).toBe(1003);expect(both[0].receivedPaise).toBe(404);expect(monthlySeries(f,new Set(['2'])).length).toBe(1);expect(monthlySeries(f,new Set())).toEqual([])});
 it('checks finance ranges before asking the server',()=>{expect(validateRange('2026-04-01','2026-10-19')).toBe('');expect(validateRange('2026-10-19','2026-04-01')).toMatch(/before/);expect(validateRange('2025-01-01','2026-01-02')).toMatch(/366/);expect(validateRange('2024-01-01','2024-12-31')).toBe('');expect(validateRange('','2026-01-01')).toMatch(/both/)});
 it('lists the last six months ending this month',()=>{expect(lastMonths(TODAY)).toEqual(['2026-05','2026-06','2026-07','2026-08','2026-09','2026-10']);expect(lastMonths('2026-02-03',3)).toEqual(['2025-12','2026-01','2026-02'])});
});
describe('invoice lifecycle',()=>{
 it('overdue takes precedence over partial payment',()=>{expect(invoiceStatus(invoice,[payment],TODAY)).toBe('overdue');expect(invoiceBalance(invoice,[payment])).toBe(6000);expect(invoiceStatus(invoice,[{...payment,amountPaise:10000}],TODAY)).toBe('paid');expect(invoiceStatus({...invoice,dueDate:'2026-10-30'},[payment],TODAY)).toBe('partly_paid')});
 it('validates unique numbers, dates and positive paise; a blank number is auto-numbered by the server',()=>{expect(validateInvoice({...invoice,id:'new'},[invoice])).toContain('unique');expect(validateInvoice({...invoice,id:'',number:''},[invoice])).toBe('');expect(validateInvoice({...invoice,dueDate:'2026-09-30'},[])).toContain('Due date');expect(validateInvoice({...invoice,amountPaise:0},[])).toContain('positive')});
 it('rejects overpayment, draft payments and future dates',()=>{expect(validatePayment({...payment,amountPaise:10001},invoice,[],TODAY)).toContain('outstanding');expect(validatePayment(payment,{...invoice,state:'draft'},[],TODAY)).toContain('sent');expect(validatePayment({...payment,date:'2026-10-20'},invoice,[],TODAY)).toContain('future');expect(validatePayment(payment,invoice,[],TODAY)).toBe('')});
});
describe('pending approval totals',()=>{
 it('sums the server pending figures for the chosen projects',()=>{
  const f=makeWorkspace().finance;f.projects[0].pendingExpensesPaise=5000;f.projects[0].pendingExpensesCount=2;f.projects[1].pendingExpensesPaise=700;f.projects[1].pendingExpensesCount=1;
  expect(financeTotals(f,new Set(['1','2']))).toMatchObject({pendingPaise:5700,pendingCount:3});
  expect(financeTotals(f,new Set(['2']))).toMatchObject({pendingPaise:700,pendingCount:1});
  expect(financeTotals(makeWorkspace().finance,new Set(['1']))).toMatchObject({pendingPaise:0,pendingCount:0});
 });
});
