import {describe,it,expect} from 'vitest';
import {makeWorkspace} from '../../test/fixture';
import {validateProject} from './domain';
describe('project validation',()=>{
 it('accepts server projects',()=>{const s=makeWorkspace();for(const p of s.projects)expect(validateProject(p,s)).toBe('')});
 it('rejects duplicate codes and negative budgets',()=>{const s=makeWorkspace(),p=structuredClone(s.projects[0]);p.id='';expect(validateProject(p,s)).toContain('code');p.code='UNIQUE';p.budgetPaise=-1;expect(validateProject(p,s)).toContain('zero')});
 it('guards the final manager and unknown workers',()=>{const s=makeWorkspace(),p=structuredClone(s.projects[0]);p.managerIds=[];expect(validateProject(p,s)).toContain('at least one manager');p.managerIds=['2'];p.memberIds=['unknown'];expect(validateProject(p,s)).toContain('team members')});
 it('accepts a manager as a working team member',()=>{const s=makeWorkspace(),p=structuredClone(s.projects[0]);const manager=s.people.find(person=>person.role==='manager');expect(manager).toBeDefined();p.memberIds=[...p.memberIds,manager!.id];p.allocations[manager!.id]=36000;expect(validateProject(p,s)).toBe('')});
 it('validates allocation, dates and unique folder names',()=>{const s=makeWorkspace(),p=structuredClone(s.projects[0]);p.allocations={'4':-1};expect(validateProject(p,s)).toContain('allocations');p.allocations={};p.dueDate='2000-01-01';expect(validateProject(p,s)).toContain('Due date');p.dueDate='2099-01-01';p.folders=['Drawings','drawings'];expect(validateProject(p,s)).toContain('unique')});
});
