import type {Workspace} from '../contracts';
/** A small server-shaped workspace for unit tests. */
export function makeWorkspace():Workspace{
 const person=(id:string,name:string,role:'admin'|'manager'|'worker',username:string)=>({id,name,role,email:`${username}@example.com`,username,employeeId:role==='admin'?'':`SQ-00${id}`,designation:role,initials:name.split(' ').map(x=>x[0]).join(''),color:'#ddd9ff',enabled:true});
 const people=[person('1','Ada Admin','admin','admin'),person('2','Mia Manager','manager','manager1'),person('3','Max Manager','manager','manager2'),person('4','Wes Worker','worker','wes'),person('5','Wendy Worker','worker','wendy'),person('6','Wade Worker','worker','wade')];
 const project=(id:string,code:string,manager:string,members:string[])=>({id,code,name:`Project ${code}`,client:'Client',location:'Pune',type:'Residential',status:'active' as const,description:'',allocatedSeconds:3600000,budgetPaise:5000000,exhaustionPolicy:'warn' as const,managerIds:[manager],memberIds:members,allocations:Object.fromEntries(members.map(m=>[m,360000])),folders:['Architecture','Structure'],startDate:'2026-08-01',dueDate:'2026-12-31',progress:40,color:'#e3eadf'});
 const projects=[project('1','P-001','2',['4','5']),project('2','P-002','3',['6'])];
 const row=(id:string,code:string)=>({id,code,name:`Project ${code}`,client:'Client',budgetPaise:5000000,labourPaise:100000,expensesPaise:200000,costPaise:300000,invoicedPaise:1000000,receivedPaise:400000,outstandingPaise:600000,overduePaise:0,profitPaise:700000,marginPct:70,budgetUsedPct:6,labourIncomplete:false});
 const rows=[row('1','P-001'),{...row('2','P-002'),labourIncomplete:true}];
 const sum=(k:keyof ReturnType<typeof row>)=>rows.reduce((n,r)=>n+(r[k] as number),0);
 return {
  now:'2026-10-19T06:00:00Z',today:'2026-10-19',user:people[0],people,projects,
  tasks:[{id:'1',projectId:'1',name:'Floor plans',status:'todo',allocatedSeconds:72000,assigneeId:'4',dueDate:'2026-12-06'}],
  sessions:[{id:'s1',personId:'4',projectId:'1',taskId:'1',start:'2026-10-19T04:00:00Z',end:null,activeSeconds:28000,idleSeconds:4400,overtimeSeconds:3600,breakSeconds:600,activity:'active',lunch:false,unexpectedEnd:false,app:'AutoCAD'}],
  alerts:[{id:'1',projectId:'1',personId:'4',type:'allocation_exceeded',message:'Exceeded',createdAt:'2026-10-19T05:00:00Z',read:false,acknowledged:false}],
  files:[{id:'f1',projectId:'1',folder:'Architecture',name:'Ground floor plan.pdf',type:'pdf',size:'1 MB',updatedAt:'2026-10-19T05:00:00Z',uploaderId:'1',editingBy:null,versions:[{id:'1',number:1,uploaderId:'1',createdAt:'2026-10-19T05:00:00Z',note:'First issue',size:'1 MB',url:'/api/app/files/versions/1/download'}]}],
  dailyReports:[{id:'r1',projectId:'1',personId:'4',date:'2026-10-18',summary:'Worked on layouts',taskIds:['1'],notes:'',hours:6}],
  devices:[{id:'1',personId:'4',name:'WS-01',os:'Windows 11',lastSeen:'2026-10-19T05:00:00Z',ip:'10.0.0.4',status:'approved'}],
  rates:[{id:'1',personId:'4',effectiveDate:'2026-10-01',hourlyPaise:95000}],
  expenses:[{id:'1',projectId:'1',date:'2026-10-13',category:'travel',amountPaise:450000,supplier:'Uber',description:'Taxi',status:'approved',source:'web',submittedBy:'2',submittedByName:'Mia Manager',decidedBy:'',decidedByName:'',decidedAt:null,rejectReason:''}],
  invoices:[{id:'1',projectId:'1',number:'SQ-2026-0001',issueDate:'2026-10-01',dueDate:'2026-10-10',amountPaise:10000,state:'sent',description:'Design'}],
  payments:[{id:'1',invoiceId:'1',date:'2026-10-10',amountPaise:4000,method:'bank',reference:'REF'}],
  siteVisits:[],
  finance:{from:'2026-04-01',to:'2026-10-19',projects:rows,totals:{...row('','' ),budgetPaise:sum('budgetPaise'),labourPaise:sum('labourPaise'),expensesPaise:sum('expensesPaise'),costPaise:sum('costPaise'),invoicedPaise:sum('invoicedPaise'),receivedPaise:sum('receivedPaise'),outstandingPaise:sum('outstandingPaise'),overduePaise:0,profitPaise:sum('profitPaise'),labourIncomplete:true}},
 };
}
