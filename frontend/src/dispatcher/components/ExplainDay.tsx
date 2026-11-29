import { useState } from 'react';
import { explainDay, type AiExplanation } from '../../shared/api/client';
import { ui } from '../../shared/ui';
import { useAiEnabled } from './useAiEnabled';

/** A plain-words summary of the day. Shown only when AI assist is on; says who wrote it. */
export default function ExplainDay({ date }: { date: string }) {
  const enabled = useAiEnabled('explain');
  const [result, setResult] = useState<AiExplanation | null>(null);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  if (!enabled) return null;

  async function run() {
    setBusy(true);
    setFailed(false);
    try {
      setResult(await explainDay(date));
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mb-4">
      <button type="button" className={ui.btnSmall} onClick={() => void run()} disabled={busy}>
        {busy ? 'Summarising…' : 'Summarise this day'}
      </button>
      {failed && <p className={`${ui.error} mt-2`}>Could not summarise right now.</p>}
      {result && (
        <p className="mt-2 text-sm" role="status">
          {result.text}{' '}
          <span className={ui.muted}>
            ({result.source === 'ai' ? 'worded by AI from the plan’s facts' : 'standard wording'})
          </span>
        </p>
      )}
    </div>
  );
}
