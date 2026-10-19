import {describe,it,expect} from 'vitest';
import {safeReturn,sessionValid} from './session';
const session={token:'t',expiresAt:'2026-10-19T12:00:00Z',user:{}};
describe('console session',()=>{
 it('is valid until the server expiry and never slides',()=>{const end=Date.parse(session.expiresAt);expect(sessionValid(session,end-1)).toBe(true);expect(sessionValid(session,end)).toBe(false);expect(sessionValid(null,0)).toBe(false);expect(sessionValid({...session,expiresAt:'nonsense'},0)).toBe(false)});
 it('allows internal return routes only',()=>{expect(safeReturn(null)).toBe('/');expect(safeReturn('/login?return=%2Ffinance')).toBe('/');expect(safeReturn('https://evil.com')).toBe('/');expect(safeReturn('//evil.com')).toBe('/');expect(safeReturn('/finance')).toBe('/finance');expect(safeReturn('/projects/pr1')).toBe('/projects/pr1')})
});
