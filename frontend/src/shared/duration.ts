/** 45 -> "45 min", 60 -> "1 h", 85 -> "1 h 25 min", 150 -> "2 h 30 min". Hours from an hour up. */
export function durationText(minutes: number): string {
  const whole = Math.round(minutes);
  const h = Math.floor(whole / 60);
  const m = whole % 60;
  if (h === 0) return `${whole} min`;
  return m === 0 ? `${h} h` : `${h} h ${m} min`;
}
