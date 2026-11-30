// No look-alike characters (0/O, 1/l/I), so it can be read out or typed from a message.
const LETTERS = 'abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ';
const DIGITS = '23456789';

/** A random temporary password: 12 letters and digits, always including a digit. */
export function temporaryPassword(): string {
  const pick = (set: string, n: number) => {
    const bytes = crypto.getRandomValues(new Uint32Array(n));
    return Array.from(bytes, (b) => set[b % set.length]).join('');
  };
  return `${pick(LETTERS, 8)}${pick(DIGITS, 2)}${pick(LETTERS, 2)}`;
}
