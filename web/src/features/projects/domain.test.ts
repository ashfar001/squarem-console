import {describe,it,expect} from 'vitest';
import {createSeed} from '../../data';
import {validateProject} from './domain';
describe('project validation',()=>{
 it('accepts seeded projects',()=>{const s=createSeed();for(const p of s.projects)expect(validateProject(p,s)).toBe('')});
 it('rejects duplicate codes and negative budgets',()=>{const s=createSeed(),p=structuredClone(s.projects[0]);p.id='new';expect(validateProject(p,s)).toContain('code');p.code='UNIQUE';p.budgetPaise=-1;expect(validateProject(p,s)).toContain('zero')});
 it('guards the final manager and unknown workers',()=>{const s=createSeed(),p=structuredClone(s.projects[0]);p.managerIds=[];expect(validateProject(p,s)).toContain('at least one manager');p.managerIds=['p2'];p.memberIds=['unknown'];expect(validateProject(p,s)).toContain('team members')});
 it('validates allocation, dates and unique folder names',()=>{const s=createSeed(),p=structuredClone(s.projects[0]);p.allocations={p4:-1};expect(validateProject(p,s)).toContain('allocations');p.allocations={};p.dueDate='2000-01-01';expect(validateProject(p,s)).toContain('Due date');p.dueDate='2099-01-01';p.folders=['Drawings','drawings'];expect(validateProject(p,s)).toContain('unique')});
});
