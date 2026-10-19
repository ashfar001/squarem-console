import {describe,it,expect} from 'vitest';
import {dailyWorked,groupedHours,overtime,overtimeOnDate,worked,workedOnDate} from './model';
import type {Session} from '../../contracts';
const session:Session={id:'s',personId:'p',projectId:'pr',taskId:'t',start:'2026-10-18T04:00:00Z',end:null,activeSeconds:28000,idleSeconds:4400,breakSeconds:3600,activity:'active',lunch:false,unexpectedEnd:false,app:'CAD'};
describe('activity reporting',()=>{it('counts active and idle but excludes breaks',()=>expect(worked(session)).toBe(32400));it('counts overtime as a subset of worked time',()=>expect(overtime([session])).toBe(3600));it('groups by local report day',()=>expect(groupedHours([{...session,start:'2026-10-17T20:00:00Z'}],'day')).toEqual([['2026-10-18',32400]]));it('aggregates distinct projects',()=>expect(groupedHours([session,{...session,projectId:'other'}],'project')).toHaveLength(2))});

it('splits worked time at India midnight without adding overtime twice',()=>{const cross={...session,start:'2026-10-18T17:30:00Z',end:'2026-10-18T19:30:00Z',activeSeconds:7200,idleSeconds:0,breakSeconds:0};expect(dailyWorked(cross)).toEqual([['2026-10-18',3600],['2026-10-19',3600]]);expect(overtime([cross])).toBe(0)});

it('excludes old sessions from today totals and overtime',()=>{expect(workedOnDate([session],'2026-10-19','p')).toBe(0);expect(overtimeOnDate([session],'2026-10-19')).toBe(0);expect(overtimeOnDate([session],'2026-10-18')).toBe(3600)});
