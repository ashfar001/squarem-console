import {describe,it,expect} from 'vitest';
import {makeWorkspace} from '../../test/fixture';
import {documentData} from './model';
describe('document browsing',()=>{
 it('combines project folder and case-insensitive name filters',()=>{const state=makeWorkspace(),file=state.files[0],admin=state.people[0];const data=documentData(state,admin,file.projectId,file.folder,'GROUND FLOOR');expect(data.files).toHaveLength(1);expect(data.files[0].id).toBe(file.id);expect(documentData(state,admin,'','','nonexistent').files).toHaveLength(0);expect(documentData(state,admin,'2','','').files).toHaveLength(0)});
 it('combines daily report person and date filters',()=>{const state=makeWorkspace(),report=state.dailyReports[0];expect(documentData(state,state.people[0],report.projectId,'','',report.personId,report.date).dailyReports).toHaveLength(1);expect(documentData(state,state.people[0],'','','','','2020-01-01').dailyReports).toHaveLength(0)})});
