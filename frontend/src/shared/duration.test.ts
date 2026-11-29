import { describe, expect, it } from 'vitest';
import { durationText } from './duration';

describe('durationText', () => {
  it('keeps minutes under an hour', () => {
    expect(durationText(0)).toBe('0 min');
    expect(durationText(45)).toBe('45 min');
    expect(durationText(59)).toBe('59 min');
  });
  it('uses hours from an hour up', () => {
    expect(durationText(60)).toBe('1 h');
    expect(durationText(85)).toBe('1 h 25 min');
    expect(durationText(150)).toBe('2 h 30 min');
    expect(durationText(1440)).toBe('24 h');
  });
  it('rounds to whole minutes', () => {
    expect(durationText(59.6)).toBe('1 h');
    expect(durationText(12.4)).toBe('12 min');
  });
});
