export function Skeleton({rows = 3}: {rows?: number}) {
  return (
    <div className="skeleton-stack" aria-busy="true">
      {Array.from({length: rows}).map((_, index) => (
        <span className="skeleton" key={index} />
      ))}
    </div>
  );
}
