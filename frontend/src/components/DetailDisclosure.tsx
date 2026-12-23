import {useState} from "react";

type Props = {
  label?: string;
  detail?: string;
};

export function DetailDisclosure({label = "查看技术详情", detail}: Props) {
  const [open, setOpen] = useState(false);
  if (!detail) return null;
  return (
    <div className="detail-disclosure">
      <button aria-expanded={open} className="detail-toggle" onClick={() => setOpen((value) => !value)} type="button">
        {label}
      </button>
      {open && <pre>{detail}</pre>}
    </div>
  );
}
