import { useState } from 'react';
import Dialog from '../../shared/components/Dialog';
import PinMap, { type LatLng } from '../../shared/map/PinMap';
import { ui } from '../../shared/ui';

interface Props {
  address: string;
  current: LatLng | null;
  onUse: (spot: LatLng) => void;
  onClose: () => void;
}

/** Click the map where the workstation is. Nothing changes until "Use this spot". */
export default function OfficeSpotDialog({ address, current, onUse, onClose }: Props) {
  const [draft, setDraft] = useState<LatLng | null>(null);
  const shown = draft ?? current;
  return (
    <Dialog title="Place your workstation on the map" onClose={onClose}>
      <p className={ui.muted}>
        {address.trim() ? `Address: ${address}. ` : ''}Click the map, or drag the pin, to where your
        workstation is. Jobs are planned from here.
      </p>
      <PinMap pin={shown} onPick={setDraft} wheelZoom height={340} />
      <div className="mt-3 flex flex-wrap gap-2">
        <button
          type="button"
          className={ui.btn}
          disabled={!draft}
          onClick={() => draft && onUse(draft)}
        >
          Use this spot
        </button>
        <button type="button" className={ui.btnSmall} onClick={onClose}>
          Cancel
        </button>
      </div>
    </Dialog>
  );
}
