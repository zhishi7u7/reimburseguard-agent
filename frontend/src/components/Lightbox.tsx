import {useEffect} from "react";
import {X} from "lucide-react";

type Props = {
  open: boolean;
  src: string;
  filename?: string;
  textContent?: string;
  title: string;
  onClose(): void;
};

function fileKind(src: string, filename?: string) {
  const value = filename || src;
  if (/\.(pdf)($|\?)/i.test(value)) return "pdf";
  if (/\.(png|jpe?g|webp|gif|bmp)($|\?)/i.test(value)) return "image";
  if (/\.(txt|md|csv)($|\?)/i.test(value)) return "text";
  return "other";
}

export function Lightbox({open, src, filename, textContent, title, onClose}: Props) {
  useEffect(() => {
    if (!open) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose, open]);

  if (!open || !src) return null;
  const kind = fileKind(src, filename);

  return (
    <div className="lightbox-backdrop" onClick={onClose}>
      <section
        aria-label={title}
        aria-modal="true"
        className="lightbox"
        role="dialog"
        onClick={(event) => event.stopPropagation()}
      >
        <header className="lightbox-head">
          <h2>{title}</h2>
          <button aria-label="关闭预览" className="lightbox-close" type="button" onClick={onClose}>
            <X size={20} />
          </button>
        </header>
        <div className="lightbox-body">
          {kind === "pdf" ? (
            <iframe className="lightbox-frame" src={src} title={title} />
          ) : kind === "image" ? (
            <img className="lightbox-image" src={src} alt={title} />
          ) : kind === "text" && textContent ? (
            <div className="lightbox-text-wrap">
              <small>上传阶段已提取原文，可直接核对邮件票据内容。</small>
              <pre className="lightbox-text">{textContent}</pre>
            </div>
          ) : (
            <div className="lightbox-fallback">
              <p>该原件类型不适合内嵌预览，可以在新标签中打开核对。</p>
              <a className="btn btn-secondary" href={src} rel="noreferrer" target="_blank">
                在新标签打开原件
              </a>
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
