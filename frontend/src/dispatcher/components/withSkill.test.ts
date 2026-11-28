import { describe, expect, it } from 'vitest';
import { withSkill } from './withSkill';

const plumbers = { id: 1, name: 'Plumbers', description: null, is_custom: false };
const pool = { id: 7, name: 'Pool cleaning', description: null, is_custom: true };

describe('withSkill', () => {
  it('adds a new skill in name order, and never twice', () => {
    expect(withSkill([plumbers], pool).map((s) => s.name)).toEqual(['Plumbers', 'Pool cleaning']);
    expect(withSkill([plumbers, pool], pool)).toHaveLength(2);
    expect(withSkill([pool], plumbers).map((s) => s.name)).toEqual(['Plumbers', 'Pool cleaning']);
  });
});
