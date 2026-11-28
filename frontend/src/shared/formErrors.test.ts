import { describe, expect, it } from 'vitest';
import { listOf, newAccountProblems } from './formErrors';

describe('newAccountProblems', () => {
  it('asks for all three when empty', () => {
    expect(Object.keys(newAccountProblems({ full_name: '', email: '', password: '' }))).toEqual([
      'full_name',
      'email',
      'password',
    ]);
  });
  it('treats spaces as empty and rejects a badly shaped email', () => {
    const found = newAccountProblems({ full_name: '  ', email: 'ada@', password: 'x' });
    expect(found.full_name).toBeTruthy();
    expect(found.email).toContain('valid email');
    expect(found.password).toBeUndefined();
  });
  it('is quiet when everything is there', () => {
    expect(newAccountProblems({ full_name: 'Ada', email: 'ada@x.com', password: 'p' })).toEqual({});
  });
});

describe('listOf', () => {
  it('reads like a sentence', () => {
    expect(listOf([])).toBe('');
    expect(listOf(['Name'])).toBe('Name');
    expect(listOf(['Name', 'Address'])).toBe('Name and Address');
    expect(listOf(['Name', 'Problem', 'Address'])).toBe('Name, Problem and Address');
  });
});
