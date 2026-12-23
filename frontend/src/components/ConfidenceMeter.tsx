export function ConfidenceMeter({label, value, low}: {label: string; value: number; low?: boolean}) {
  const pct = Math.round((value || 0) * 100);
  return (
    <div className={`confidence ${low ? "is-low" : ""}`}>
      <span>{label}</span>
      <div className="confidence-track" aria-label={`${label} 置信度 ${pct}%`}>
        <i style={{width: `${Math.max(0, Math.min(100, pct))}%`}} />
      </div>
      <b>{pct}%</b>
    </div>
  );
}
