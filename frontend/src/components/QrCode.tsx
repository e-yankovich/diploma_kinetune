// QR code of the check-in link, drawn in the browser (library "qrcode", MIT):
// the code is calculated from the link and drawn as one SVG path, nothing is
// stored or loaded from elsewhere. Black on white with a quiet zone, so phone
// cameras read it also from a projector.
import { create } from 'qrcode';
import { useMemo } from 'react';

interface Props {
  value: string;
  /** accessible name, e.g. "QR code of the check-in link" */
  label: string;
  className?: string;
}

const QUIET_ZONE = 2; // modules of white space around the code

export function QrCode({ value, label, className }: Props) {
  const { size, path } = useMemo(() => {
    const qr = create(value, { errorCorrectionLevel: 'M' });
    const n = qr.modules.size;
    let d = '';
    for (let row = 0; row < n; row += 1) {
      for (let col = 0; col < n; col += 1) {
        if (qr.modules.get(row, col)) d += `M${col + QUIET_ZONE} ${row + QUIET_ZONE}h1v1h-1z`;
      }
    }
    return { size: n + 2 * QUIET_ZONE, path: d };
  }, [value]);

  return (
    <svg
      className={className ? `qr ${className}` : 'qr'}
      viewBox={`0 0 ${size} ${size}`}
      role="img"
      aria-label={label}
      shapeRendering="crispEdges"
    >
      <rect width={size} height={size} fill="#fff" />
      <path d={path} fill="#1c1c1a" />
    </svg>
  );
}
