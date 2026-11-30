import { useEffect, useRef, useState, type FormEvent } from 'react';
import {
  createJob,
  fetchOrganization,
  fetchJobCategories,
  fetchSkills,
  lookupAddress,
  pinJob,
  suggestJob,
  updateJob,
  type AddressCheck,
  type Skill,
} from '../../shared/api/client';
import { ApiError } from '../../shared/api/http';
import NewWorkType from './NewWorkType';
import SkillPicker from './SkillPicker';
import { useAiEnabled } from './useAiEnabled';
import { withSkill } from './withSkill';
import {
  CATEGORY_DEFAULT_MINUTES,
  COMPLEXITY_LABEL,
  CATEGORY_LABEL,
  type JobCategory,
  type JobCategoryInfo,
  type JobComplexity,
  type JobCreateInput,
  type JobDetail,
  type JobPriority,
} from '../../shared/api/models';
import { splitLocal, toIso, zoneAbbreviation } from '../../shared/jobTime';
import { timezoneLabel } from '../../shared/api/models';
import { useOrgTimezone } from '../../shared/useOrgTimezone';
import PinMap, { type LatLng } from '../../shared/map/PinMap';
import { notifyJobsChanged } from '../../shared/usePolling';
import { focusFirstInvalid, listOf } from '../../shared/formErrors';
import { ui } from '../../shared/ui';
import { durationText } from '../../shared/duration';

const ZIP = /^\d{5}(-\d{4})?$/;
// A ZIP typed at the end of the address ("... Austin, TX 78701") is picked up automatically.
const TRAILING_ZIP = /\b(\d{5}(?:-\d{4})?)\s*$/;

/** The job's title is the first line of the problem, so the dispatcher types it once. */
function deriveTitle(description: string, typeLabel: string): string {
  const first = description.trim().split(/\n|(?<=[.!?])\s/)[0] ?? '';
  if (first === '') return `${typeLabel} job`;
  if (first.length <= 70) return first;
  return first.slice(0, 70).replace(/\s+\S*$/, '') + '…';
}

const typeButton = (on: boolean) =>
  `min-h-11 rounded-full border-[1.5px] px-4 text-sm font-semibold ${
    on ? 'border-brand bg-brand-soft text-brand-ink' : 'border-line-strong bg-surface hover:bg-canvas'
  }`;

// Where each field sits on the form, top to bottom, and what the person calls it.
const FIELDS: [string, string][] = [
  ['customer_name', 'Name'],
  ['description', 'Problem'],
  ['title', 'Title'],
  ['address', 'Address'],
  ['postal_code', 'ZIP code'],
  ['slot_start', 'Day'],
  ['slot_end', 'Time'],
  ['any_time_on', 'Day'],
  ['estimated_duration_minutes', 'Time needed'],
  ['skill_ids', 'Skills'],
];

const hhmm = (t: string | null | undefined, fallback: string) =>
  t ? t.slice(0, 5) : fallback;
// "other" is not a button of its own: kinds of work the organization added are listed after these.
const CATEGORIES = (Object.keys(CATEGORY_LABEL) as JobCategory[]).filter((c) => c !== 'other');
const PRIORITIES: { value: JobPriority; label: string }[] = [
  { value: 'low', label: 'Low' },
  { value: 'normal', label: 'Normal' },
  { value: 'high', label: 'High' },
];

interface Props {
  /** Present = edit this job; absent = create a new one. */
  job?: JobDetail;
  onSaved: (job: JobDetail) => void;
  onCancel: () => void;
  /** Called when the server says the job changed under us (409): reload it. */
  onReload?: () => void;
}

export default function JobForm({ job, onSaved, onCancel, onReload }: Props) {
  const editing = job !== undefined;
  const zone = useOrgTimezone();
  // Once a job is planned, the address, time and skills are frozen (the API enforces it too).
  const locked = editing && job.status !== 'unassigned';

  const start = job?.slot_start ? splitLocal(job.slot_start) : null;
  const end = job?.slot_end ? splitLocal(job.slot_end) : null;

  const [skills, setSkills] = useState<Skill[]>([]);
  const [categoryInfo, setCategoryInfo] = useState<JobCategoryInfo[]>([]);
  const [complexity, setComplexity] = useState<JobComplexity>(job?.complexity ?? 'major');
  const [office, setOffice] = useState<LatLng | null>(null);
  const [titleText, setTitleText] = useState(job?.title ?? '');
  const [customerName, setCustomerName] = useState(job?.customer_name ?? '');
  const [customerPhone, setCustomerPhone] = useState(job?.customer_phone ?? '');
  const [category, setCategory] = useState<JobCategory>(
    job?.category ?? 'hvac',
  );
  // A kind of work the organization added (category "other"): the skill that names it.
  const [customSkillId, setCustomSkillId] = useState<number | null>(
    job?.category === 'other' ? (job.acceptable_skills[0]?.id ?? null) : null,
  );
  const [addingType, setAddingType] = useState(false);
  const aiEnabled = useAiEnabled('intake');
  const [aiBusy, setAiBusy] = useState(false);
  const [aiNote, setAiNote] = useState('');
  const [description, setDescription] = useState(job?.description ?? '');
  const [address, setAddress] = useState(job?.address ?? '');
  const [postalCode, setPostalCode] = useState(job?.postal_code ?? '');
  const [duration, setDuration] = useState(
    String(job?.estimated_duration_minutes ?? ''),
  );
  const [urgent, setUrgent] = useState(job?.is_urgent ?? false);
  const [priority, setPriority] = useState<JobPriority>(job?.priority ?? 'normal');
  // "Any time that day": the customer agreed to the day only. Sent as the day, and
  // the server turns it into the opening hours.
  const [anyTime, setAnyTime] = useState(job ? job.slot_is_fixed === false : false);
  const [hours, setHours] = useState<{ from: string; to: string } | null>(null);
  const [slotDate, setSlotDate] = useState(start?.date ?? '');
  // The window defaults to the organization's working day, so most jobs need no typing here.
  const [slotStart, setSlotStart] = useState(start?.time ?? '08:00');
  const [slotEnd, setSlotEnd] = useState(end?.time ?? '17:00');
  // Until the dispatcher touches the chips, the skills follow the category.
  const [skillsTouched, setSkillsTouched] = useState(editing);
  const [pickedSkills, setPickedSkills] = useState<number[]>(
    job?.acceptable_skills.map((s) => s.id) ?? [],
  );
  const [errors, setErrors] = useState<Record<string, string>>({});
  const formRef = useRef<HTMLFormElement>(null);
  const [moreOpen, setMoreOpen] = useState(false);
  const [conflict, setConflict] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    fetchSkills()
      .then(setSkills)
      .catch(() => setSkills([]));
    fetchJobCategories()
      .then(setCategoryInfo)
      .catch(() => setCategoryInfo([])); // the chips then start empty: pick them by hand
    fetchOrganization()
      .then((o) => {
        setHours({ from: hhmm(o.work_start, '08:00'), to: hhmm(o.work_end, '17:00') });
        if (editing) return;
        setSlotStart(hhmm(o.work_start, '08:00'));
        setSlotEnd(hhmm(o.work_end, '17:00'));
        if (o.lat != null && o.lng != null) setOffice({ lat: o.lat, lng: o.lng });
      })
      .catch(() => undefined);
  }, [editing]);

  const zipInAddress = TRAILING_ZIP.exec(address.trim())?.[1] ?? null;
  const zip = zipInAddress ?? postalCode;
  const showZipField =
    zipInAddress === null && (editing || address.trim() !== '');

  // Address check (new jobs): runs when the dispatcher leaves the address, so there is no button to press.
  const [check, setCheck] = useState<AddressCheck | null>(null);
  const [checking, setChecking] = useState(false);
  const [pin, setPin] = useState<LatLng | null>(null);
  const [checkedKey, setCheckedKey] = useState('');

  async function checkAddress() {
    const key = `${address.trim()}|${zip}`;
    if (editing || address.trim() === '' || !ZIP.test(zip) || key === checkedKey) return;
    setCheckedKey(key);
    setChecking(true);
    setPin(null);
    try {
      setCheck(await lookupAddress(address.trim(), zip));
    } catch {
      setCheck({ status: 'failed', lat: null, lng: null, label: '' });
    } finally {
      setChecking(false);
    }
  }
  // Until the dispatcher sets it, the duration follows the category.
  const minutes =
    duration !== '' ? duration : String(CATEGORY_DEFAULT_MINUTES[category]);

  // Until the chips are touched, the skills follow the category and whether the job is minor
  // (the specialist and its helpers) or major (the specialist only): the server's rule table.
  const info = categoryInfo.find((c) => c.value === category);
  const categoryDefaults = (complexity === 'minor' ? info?.minor_skill_ids : info?.major_skill_ids) ?? [];
  const skillIds = skillsTouched ? pickedSkills : categoryDefaults;

  const typeLabel =
    category === 'other'
      ? (skills.find((x) => x.id === customSkillId)?.name ?? CATEGORY_LABEL.other)
      : CATEGORY_LABEL[category];
  // Kinds of work the organization added (and the one this job already has, if any).
  const customTypes = skills.filter((x) => x.is_custom || x.id === customSkillId);

  function pickTrade(c: JobCategory) {
    if (category === 'other') {
      // leaving a custom kind of work: the skills go back to following the trade
      const rule = categoryInfo.find((i) => i.value === c);
      setSkillsTouched(editing);
      setPickedSkills((complexity === 'minor' ? rule?.minor_skill_ids : rule?.major_skill_ids) ?? []);
    }
    setCategory(c);
    setCustomSkillId(null);
    setAddingType(false);
  }

  // Fills the type, urgency, priority and time from the description. Never saves; the dispatcher checks it.
  async function suggest() {
    setAiBusy(true);
    setAiNote('');
    try {
      const s = await suggestJob(description);
      if (s.category !== 'other') pickTrade(s.category as JobCategory);
      if (s.is_urgent !== undefined) setUrgent(s.is_urgent);
      if (s.priority) setPriority(s.priority as JobPriority);
      if (s.estimated_duration_minutes) setDuration(String(s.estimated_duration_minutes));
      setAiNote('Suggested by AI. Check each field before saving.');
    } catch (e) {
      // The server says why (no key, wrong model, allowance used up) so a failure can be fixed.
      setAiNote(
        e instanceof ApiError && e.message ? e.message : 'No suggestion this time. Fill the form in by hand.',
      );
    } finally {
      setAiBusy(false);
    }
  }

  function pickCustom(skill: Skill) {
    setCategory('other');
    setCustomSkillId(skill.id);
    setComplexity('major'); // helpers only exist for the preset trades
    setSkillsTouched(true);
    setPickedSkills([skill.id]);
    setAddingType(false);
  }

  function validate(): Record<string, string> {
    const found: Record<string, string> = {};
    if (!customerName.trim()) found.customer_name = 'Enter the customer’s name.';
    if (!description.trim()) found.description = 'Describe the problem in a sentence.';
    if (editing && !titleText.trim()) found.title = 'Enter a title.';
    if (!locked) {
      if (!address.trim()) found.address = 'Enter the address.';
      if (address.trim() && !ZIP.test(zip)) found.postal_code = 'Add the ZIP code, like 12345.';
      if (!urgent) {
        if (!slotDate) found.slot_start = 'Pick the day.';
        else if (!anyTime && slotEnd <= slotStart)
          found.slot_end = 'Must be later than the start.';
      }
      if (skillIds.length === 0) found.skill_ids = 'Select at least one skill.';
    }
    return found;
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    const problems = validate();
    setErrors(problems);
    setConflict(false);
    if (Object.keys(problems).length > 0) {
      // The skills and time sit in a closed block: open it so the message can be seen.
      if (problems.skill_ids || problems.estimated_duration_minutes) setMoreOpen(true);
      setTimeout(() => focusFirstInvalid(formRef.current), 0);
      return;
    }

    const title = editing ? titleText : deriveTitle(description, typeLabel);
    const phone = customerPhone.trim() === '' ? null : customerPhone.trim();
    const slot = urgent
      ? { slot_start: null, slot_end: null }
      : anyTime
        ? { any_time_on: slotDate }
        : {
          slot_start: toIso(slotDate, slotStart),
          slot_end: toIso(slotDate, slotEnd),
        };

    setBusy(true);
    try {
      let saved: JobDetail;
      if (job) {
        saved = await updateJob(job.id, {
          version: job.version,
          title,
          description,
          customer_name: customerName,
          customer_phone: phone,
          category,
          complexity,
          priority, // not a plan field: it can change on a planned job
          ...(locked
            ? {}
            : {
                is_urgent: urgent,
                address,
                postal_code: zip,
                estimated_duration_minutes: Number(minutes),
                skill_ids: skillIds,
                ...slot,
              }),
        });
      } else {
        const input: JobCreateInput = {
          title,
          description,
          customer_name: customerName,
          customer_phone: phone,
          category,
          complexity,
          is_urgent: urgent,
          priority,
          address,
          postal_code: zip,
          estimated_duration_minutes: Number(minutes),
          ...(urgent ? {} : slot),
          // Omitted unless the dispatcher chose: the server then applies the category rule.
          ...(skillsTouched ? { skill_ids: skillIds } : {}),
        };
        saved = await createJob(input);
        if (pin) {
          // The dispatcher placed the pin by hand: apply it to the new job.
          try {
            saved = await pinJob(saved.id, pin.lat, pin.lng, saved.version);
          } catch {
            // The job exists; the Location panel on its page can place the pin again.
          }
        }
      }
      notifyJobsChanged();
      onSaved(saved);
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) setConflict(true);
      const fields = err instanceof ApiError ? err.fieldErrors : {};
      setErrors(
        err instanceof ApiError
          ? { ...fields, _: err.message }
          : { _: 'Could not reach the server.' },
      );
      if (fields.skill_ids || fields.estimated_duration_minutes) setMoreOpen(true);
      setTimeout(() => focusFirstInvalid(formRef.current), 0);
    } finally {
      setBusy(false);
    }
  }

  const fieldError = (k: string) =>
    errors[k] && <span className={ui.error}>{errors[k]}</span>;
  const showSummary = errors._ && !Object.keys(errors).some((k) => k !== '_');

  return (
    <form ref={formRef} onSubmit={onSubmit} className={ui.form} noValidate>
      {locked && (
        <p className={ui.notice}>
          This job is already planned, so its address, time and skills are
          locked. Unassign it first to change them.
        </p>
      )}

      <Section title="Customer">
        <div className={ui.row}>
          <label className={ui.label}>
            Name
            <input
              className={ui.input}
              value={customerName}
              aria-invalid={errors.customer_name ? true : undefined}
              onChange={(e) => setCustomerName(e.target.value)}
              maxLength={50}
              required
            />
            {fieldError('customer_name')}
          </label>
          <label className={ui.label}>
            <span className="whitespace-nowrap">
              Phone <span className="font-normal">(optional)</span>
            </span>
            <input
              className={ui.input}
              type="tel"
              inputMode="tel"
              value={customerPhone}
              onChange={(e) => setCustomerPhone(e.target.value)}
              maxLength={20}
              title="Digits, spaces, + ( ) - . only, e.g. +1 (555) 123-4567"
            />
            {fieldError('customer_phone')}
          </label>
        </div>
      </Section>

      <Section title="The problem">
        <div
          className="flex flex-wrap gap-2"
          role="radiogroup"
          aria-label="Type of work"
        >
          {CATEGORIES.map((c) => (
            <button
              key={c}
              type="button"
              role="radio"
              aria-checked={category === c}
              onClick={() => pickTrade(c)}
              className={typeButton(category === c)}
            >
              {CATEGORY_LABEL[c]}
            </button>
          ))}
          {customTypes.map((skill) => (
            <button
              key={skill.id}
              type="button"
              role="radio"
              aria-checked={category === 'other' && customSkillId === skill.id}
              onClick={() => pickCustom(skill)}
              className={typeButton(category === 'other' && customSkillId === skill.id)}
            >
              {skill.name}
            </button>
          ))}
          <button
            type="button"
            role="radio"
            aria-checked={addingType}
            disabled={locked}
            onClick={() => setAddingType((on) => !on)}
            className={typeButton(addingType)}
          >
            Something else…
          </button>
        </div>
        {addingType && (
          <NewWorkType
            onAdded={(skill) => {
              setSkills((list) => withSkill(list, skill));
              pickCustom(skill);
            }}
          />
        )}
        {fieldError('category')}
        <div
          role="radiogroup"
          aria-label="How big is the job"
          hidden={category === 'other'}
          className="flex flex-wrap items-center gap-2"
        >
          <span className="text-sm font-medium text-ink-muted">How big is the job?</span>
          {(['minor', 'major'] as const).map((c) => (
            <button
              key={c}
              type="button"
              role="radio"
              aria-checked={complexity === c}
              onClick={() => setComplexity(c)}
              className={`min-h-11 rounded-full border-[1.5px] px-4 text-sm font-semibold ${
                complexity === c
                  ? 'border-brand bg-brand-soft text-brand-ink'
                  : 'border-line-strong bg-surface hover:bg-canvas'
              }`}
            >
              {COMPLEXITY_LABEL[c]}
            </button>
          ))}
        </div>
        <p className={ui.muted}>
          A minor job can also go to the helper trades (a handyman for a small electrical fix, say);
          a major one needs the specialist.
        </p>
        <label className={ui.label}>
          Problem, as the customer describes it
          <textarea
            className={ui.input}
            rows={3}
            value={description}
            aria-invalid={errors.description ? true : undefined}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="e.g. The AC is blowing warm air since last night"
            required
          />
          {fieldError('description')}
        </label>
        {aiEnabled && !editing && (
          <div>
            <button
              type="button"
              className={ui.btnSmall}
              onClick={() => void suggest()}
              disabled={aiBusy || !description.trim()}
            >
              {aiBusy ? 'Thinking…' : 'Suggest the details from the problem'}
            </button>
            {aiNote && (
              <p className={ui.muted} role="status">
                {aiNote}
              </p>
            )}
          </div>
        )}
        {editing && (
          <label className={ui.label}>
            Title
            <input
              className={ui.input}
              value={titleText}
              aria-invalid={errors.title ? true : undefined}
              onChange={(e) => setTitleText(e.target.value)}
              maxLength={100}
              required
            />
            {fieldError('title')}
          </label>
        )}
      </Section>

      <Section title="Where">
        <label className={ui.label}>
          Address
          <input
            className={ui.input}
            value={address}
            aria-invalid={errors.address ? true : undefined}
            onChange={(e) => setAddress(e.target.value)}
            onBlur={checkAddress}
            maxLength={255}
            required
            disabled={locked}
            autoComplete="street-address"
            placeholder="Full address, e.g. 1204 Congress Ave, Austin, TX 78701"
          />
          {fieldError('address')}
        </label>
        {showZipField && (
          <label className={`${ui.label} max-w-48`}>
            ZIP code
            <input
              className={ui.input}
              value={postalCode}
              aria-invalid={errors.postal_code ? true : undefined}
              onChange={(e) => setPostalCode(e.target.value)}
              onBlur={checkAddress}
              maxLength={10}
              inputMode="numeric"
              disabled={locked}
            />
            {fieldError('postal_code')}
          </label>
        )}
        {editing ? (
          <p className={ui.muted}>
            If you change the address, the map location is looked up again when you save.
          </p>
        ) : (
          <AddressStatus
            check={check}
            checking={checking}
            pin={pin}
            onPick={setPin}
            office={office}
          />
        )}
      </Section>

      <Section title="When can we visit?">
        <div
          className="flex flex-wrap gap-2"
          role="radiogroup"
          aria-label="Timing"
        >
          {[
            { value: false, label: 'Pick a day' },
            { value: true, label: 'Urgent: as soon as possible' },
          ].map((o) => (
            <button
              key={o.label}
              type="button"
              role="radio"
              aria-checked={urgent === o.value}
              disabled={locked}
              onClick={() => setUrgent(o.value)}
              className={`min-h-11 rounded-full border-[1.5px] px-4 text-sm font-semibold disabled:opacity-60 ${
                urgent === o.value
                  ? 'border-brand bg-brand-soft text-brand-ink'
                  : 'border-line-strong bg-surface hover:bg-canvas'
              }`}
            >
              {o.label}
            </button>
          ))}
        </div>
        {urgent ? (
          <p className={ui.muted}>
            Urgent jobs have no time window. They are planned first.
          </p>
        ) : (
          <>
            <div className="flex flex-wrap gap-2" role="radiogroup" aria-label="Time on the day">
              {[
                { value: false, label: 'A time window' },
                { value: true, label: 'Any time that day' },
              ].map((o) => (
                <button
                  key={o.label}
                  type="button"
                  role="radio"
                  aria-checked={anyTime === o.value}
                  disabled={locked}
                  onClick={() => setAnyTime(o.value)}
                  className={`min-h-11 rounded-full border-[1.5px] px-4 text-sm font-semibold disabled:opacity-60 ${
                    anyTime === o.value
                      ? 'border-brand bg-brand-soft text-brand-ink'
                      : 'border-line-strong bg-surface hover:bg-canvas'
                  }`}
                >
                  {o.label}
                </button>
              ))}
            </div>
            <div className={ui.row}>
              <label className={ui.label}>
                Day
                <input
                  className={ui.input}
                  type="date"
                  value={slotDate}
                  aria-invalid={errors.slot_start ? true : undefined}
                  onChange={(e) => setSlotDate(e.target.value)}
                  disabled={locked}
                />
                {fieldError('slot_start')}
              </label>
              {!anyTime && (
              <>
              <label className={ui.label}>
                Available from
                <input
                  className={ui.input}
                  type="time"
                  value={slotStart}
                  onChange={(e) => setSlotStart(e.target.value)}
                  disabled={locked}
                />
              </label>
              <label className={ui.label}>
                Available until
                <input
                  className={ui.input}
                  type="time"
                  value={slotEnd}
                  onChange={(e) => setSlotEnd(e.target.value)}
                  disabled={locked}
                />
                {fieldError('slot_end')}
              </label>
              </>
              )}
            </div>
            {anyTime ? (
              <p className={ui.muted}>
                The customer is free all day, so the system may plan this job anywhere in your
                opening hours{hours ? ` (${hours.from}–${hours.to})` : ''}, in {timezoneLabel(zone)} time.
                {fieldError('any_time_on')}
              </p>
            ) : (
              <p className={ui.muted}>
                When someone can be at the address, in {timezoneLabel(zone)} time (
                {zoneAbbreviation(zone)}). The system picks the exact visit time
                inside this window.
              </p>
            )}
          </>
        )}
      </Section>

      <Section title="Priority">
        <div className="flex flex-wrap gap-2" role="radiogroup" aria-label="Priority">
          {PRIORITIES.map((o) => (
            <button
              key={o.value}
              type="button"
              role="radio"
              aria-checked={priority === o.value}
              onClick={() => setPriority(o.value)}
              className={`min-h-11 rounded-full border-[1.5px] px-4 text-sm font-semibold ${
                priority === o.value
                  ? 'border-brand bg-brand-soft text-brand-ink'
                  : 'border-line-strong bg-surface hover:bg-canvas'
              }`}
            >
              {o.label}
            </button>
          ))}
        </div>
        <p className={ui.muted}>
          When there is not room for every job, high priority jobs are placed first. It never
          overrides a skill, the opening hours or the daily limit.
        </p>
        {fieldError('priority')}
      </Section>

      <details
        open={moreOpen}
        onToggle={(e) => setMoreOpen(e.currentTarget.open)}
        className="rounded-xl border border-line bg-canvas px-4 py-3"
      >
        <summary className="cursor-pointer text-sm font-semibold">
          Set automatically: about{' '}
          {durationText(Number(minutes) || 0)}
          ,{' '}
          {skillIds.length === 0
            ? 'no skill chosen'
            : skills
                .filter((s) => skillIds.includes(s.id))
                .map((s) => s.name)
                .join(', ')}
          . Change
        </summary>
        <div className="mt-3 grid gap-4">
          <label className={`${ui.label} max-w-60`}>
            Expected duration (minutes)
            <input
              className={ui.input}
              type="number"
              min={1}
              max={1440}
              step={5}
              value={minutes}
              onChange={(e) => setDuration(e.target.value)}
              disabled={locked}
            />
            {Number(minutes) >= 60 && (
              <span className={ui.muted}>That is {durationText(Number(minutes))}.</span>
            )}
            {fieldError('estimated_duration_minutes')}
          </label>
          <SkillPicker
            skills={skills}
            selectedIds={skillIds}
            invalid={Boolean(errors.skill_ids)}
            disabled={locked}
            onChange={(ids) => {
              setSkillsTouched(true);
              setPickedSkills(ids);
            }}
            onAdded={(skill) => setSkills((list) => withSkill(list, skill))}
          />
        </div>
      </details>
      {fieldError('skill_ids')}

      {(() => {
        const bad = FIELDS.filter(([key]) => errors[key]).map(([, label]) => label);
        return (
          bad.length > 0 && (
            <p role="alert" className={`${ui.error} font-semibold`}>
              {editing ? 'Not saved yet' : 'The job is not created yet'}: check{' '}
              {listOf([...new Set(bad)])} above.
            </p>
          )
        );
      })()}

      {showSummary && !conflict && (
        <p role="alert" className={ui.error}>
          {errors._}
        </p>
      )}
      {errors.non_field_errors && (
        <p role="alert" className={ui.error}>
          {errors.non_field_errors}
        </p>
      )}
      {conflict && onReload && (
        <div className="flex flex-wrap items-center gap-3">
          <p role="alert" className={ui.error}>
            {errors._}
          </p>
          <button type="button" className={ui.btnSmall} onClick={onReload}>
            Reload the latest version
          </button>
        </div>
      )}

      <div className="flex flex-wrap gap-2">
        <button className={ui.btn} disabled={busy}>
          {busy ? 'Saving…' : editing ? 'Save changes' : 'Create job'}
        </button>
        <button type="button" className={ui.btnSmall} onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}

function Section({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <section className="grid gap-3">
      <h2 className="text-sm font-bold uppercase tracking-wide text-ink-muted">
        {title}
      </h2>
      {children}
    </section>
  );
}

function AddressStatus({
  check,
  checking,
  pin,
  onPick,
  office,
}: {
  check: AddressCheck | null;
  checking: boolean;
  pin: LatLng | null;
  onPick: (p: LatLng) => void;
  office: LatLng | null;
}) {
  if (checking) return <p className={ui.muted}>Looking up the address…</p>;
  if (!check) return <p className={ui.muted}>We find the map location as soon as you finish the address.</p>;
  if (check.status === 'ok' || check.status === 'manual') {
    return <p className="text-sm font-medium text-brand-ink">✓ Found: {check.label}</p>;
  }
  const approximate = check.status === 'approximate';
  return (
    <div className="grid gap-2">
      <p className={ui.notice}>
        {approximate
          ? 'We only found the area, not the exact spot.'
          : 'We could not find this address.'}{' '}
        {pin
          ? 'Your pin will be saved with the job.'
          : 'Check the spelling, or click the map to place the pin yourself. You can also save now and fix it later.'}
      </p>
      <PinMap
        pin={pin ?? (approximate && check.lat != null && check.lng != null ? { lat: check.lat, lng: check.lng } : null)}
        fallbackCenter={office}
        onPick={onPick}
        height={220}
      />
    </div>
  );
}
