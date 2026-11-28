/** Helpers so a form that cannot be sent says what is wrong and where. */

/** Moves the focus to the first field marked `aria-invalid`, so the person sees it. */
export function focusFirstInvalid(form: HTMLFormElement | null): void {
  const field = form?.querySelector<HTMLElement>('[aria-invalid="true"]');
  if (!field) return;
  field.scrollIntoView?.({ block: 'center', behavior: 'smooth' });
  field.focus({ preventScroll: true });
}

/** "Name, Address and ZIP code" from the labels of the fields in error, in form order. */
export function listOf(labels: string[]): string {
  if (labels.length <= 1) return labels.join('');
  return `${labels.slice(0, -1).join(', ')} and ${labels[labels.length - 1]}`;
}

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

/** The three things every new account needs; the server still judges the password's strength. */
export function newAccountProblems(v: {
  full_name: string;
  email: string;
  password: string;
}): Record<string, string> {
  const found: Record<string, string> = {};
  if (!v.full_name.trim()) found.full_name = 'Enter the full name.';
  if (!v.email.trim()) found.email = 'Enter an email address.';
  else if (!EMAIL.test(v.email.trim())) found.email = 'Enter a valid email, like name@company.com.';
  if (!v.password) found.password = 'Choose a temporary password.';
  return found;
}
