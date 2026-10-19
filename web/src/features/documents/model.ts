import type {DemoState,Person} from '../../contracts';
export function documentData(state:DemoState,_user:Person,project:string,folder:string,search:string,person='',date=''){
 const data=state, query=search.trim().toLowerCase();
 return {...data,files:data.files.filter(f=>(!project||f.projectId===project)&&(!folder||f.folder===folder)&&f.name.toLowerCase().includes(query)),dailyReports:data.dailyReports.filter(r=>(!project||r.projectId===project)&&(!person||r.personId===person)&&(!date||r.date===date)&&(r.summary+' '+r.notes).toLowerCase().includes(query))};
}
