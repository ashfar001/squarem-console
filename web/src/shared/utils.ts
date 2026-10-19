import * as XLSX from 'xlsx';
export const money=(paise:number)=>new Intl.NumberFormat('en-IN',{style:'currency',currency:'INR',maximumFractionDigits:2}).format(paise/100);
export const compactMoney=(paise:number)=>paise>=10000000?`₹${(paise/10000000).toFixed(1)}L`:paise>=100000?`₹${(paise/100000).toFixed(1)}K`:money(paise);
export const hours=(seconds:number)=>`${(seconds/3600).toFixed(1)}h`;
export const duration=(seconds:number)=>`${Math.floor(seconds/3600)}h ${Math.floor(seconds%3600/60)}m`;
export const localDate=(date:string|Date=new Date())=>new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Kolkata',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date(date));
export const formatDate=(date:string)=>new Intl.DateTimeFormat('en-IN',{day:'numeric',month:'short',year:'numeric',timeZone:'Asia/Kolkata'}).format(new Date(date));
export const formatTime=(date:string)=>new Intl.DateTimeFormat('en-IN',{hour:'2-digit',minute:'2-digit',timeZone:'Asia/Kolkata'}).format(new Date(date));
export function exportXlsx(rows:Record<string,unknown>[],filename:string){const workbook=XLSX.utils.book_new();XLSX.utils.book_append_sheet(workbook,XLSX.utils.json_to_sheet(rows),'Report');XLSX.writeFile(workbook,`${filename.replace(/\.xlsx$/,'')}.xlsx`)}
export const roundHalfUp=(numerator:number,denominator:number)=>Math.floor(numerator/denominator+0.5);
