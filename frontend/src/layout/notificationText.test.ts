import { describe, expect, it } from 'vitest';
import { agoText, notificationText } from './notificationText';

describe('notificationText', () => {
  it('says what the technician did', () => {
    expect(notificationText('ongoing', 'Sam', '')).toBe('Sam arrived');
    expect(notificationText('completed', 'Sam', '')).toBe('Sam finished the job');
    expect(notificationText('incomplete', 'Sam', 'No part')).toBe('Sam could not finish: No part');
    expect(notificationText('not_viable', 'Sam', 'Wrong address')).toBe(
      'Sam says it cannot be done: Wrong address',
    );
  });
  it('copes with a missing reason and an unknown kind', () => {
    expect(notificationText('incomplete', 'Sam', '')).toBe('Sam could not finish');
    expect(notificationText('weird', 'Sam', '')).toContain('weird');
  });
});

describe('agoText', () => {
  const now = Date.parse('2026-11-29T12:00:00Z');
  it('uses minutes, then hours and minutes', () => {
    expect(agoText('2026-11-29T11:59:50Z', now)).toBe('just now');
    expect(agoText('2026-11-29T11:48:00Z', now)).toBe('12 min ago');
    expect(agoText('2026-11-29T10:35:00Z', now)).toBe('1 h 25 min ago');
  });
});
