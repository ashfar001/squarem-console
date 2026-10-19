import type {DemoState,Person} from '../../contracts';
import {scopedData} from '../../data';
export function documentData(state:DemoState,user:Person,project:string,folder:string,search:string,person='',date=''){
 const data=scopedData(state,user), query=search.trim().toLowerCase();
 return {...data,files:data.files.filter(f=>(!project||f.projectId===project)&&(!folder||f.folder===folder)&&f.name.toLowerCase().includes(query)),dailyReports:data.dailyReports.filter(r=>(!project||r.projectId===project)&&(!person||r.personId===person)&&(!date||r.date===date)&&(r.summary+' '+r.notes).toLowerCase().includes(query))};
}
