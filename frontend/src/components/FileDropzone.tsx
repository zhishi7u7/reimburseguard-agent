import {useEffect, useRef, useState} from "react";
import {UploadCloud} from "lucide-react";

type Props = {
  onFiles(files: File[]): void;
  uploading?: boolean;
  uploadProgress?: number;
  uploadStage?: "idle" | "uploading" | "processing" | "done";
};

export function FileDropzone({onFiles, uploading = false, uploadProgress = 0, uploadStage = "idle"}: Props) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [dragging, setDragging] = useState(false);

  const acceptFiles = (nextFiles: FileList | File[]) => {
    const list = Array.from(nextFiles);
    setFiles(list);
    if (list.length) onFiles(list);
  };

  useEffect(() => {
    if (uploadStage !== "done" || uploading) return;
    setFiles([]);
    if (inputRef.current) inputRef.current.value = "";
  }, [uploadStage, uploading]);

  const safeProgress = Math.max(0, Math.min(100, Math.round(uploadProgress)));
  const statusText = uploading
    ? `上传 ${safeProgress}%`
    : uploadStage === "done"
      ? "已上传并完成 OCR，等待 Agent 理解字段"
      : "拖拽或选择票据文件";

  return (
    <div
      className={`dropzone ${dragging ? "is-dragging" : ""}`}
      onDragOver={(event) => {
        event.preventDefault();
        setDragging(true);
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={(event) => {
        event.preventDefault();
        setDragging(false);
        acceptFiles(event.dataTransfer.files);
      }}
    >
      <input
        ref={inputRef}
        id="receipt-files"
        type="file"
        multiple
        accept=".txt,.pdf,.png,.jpg,.jpeg,.webp,.bmp"
        onChange={(event) => event.target.files && acceptFiles(event.target.files)}
        disabled={uploading}
      />
      <label htmlFor="receipt-files" aria-label="选择票据文件">
        <UploadCloud size={24} aria-hidden="true" />
        <span>{statusText}</span>
      </label>
      {uploading && (
        <div className="upload-progress-wrap">
          <div
            aria-label="票据上传进度"
            aria-valuemax={100}
            aria-valuemin={0}
            aria-valuenow={safeProgress}
            className="upload-progress"
            role="progressbar"
          >
            <span style={{width: `${safeProgress}%`}} />
          </div>
          <small>文件正在上传到处理队列</small>
        </div>
      )}
      {files.length > 0 && (
        <ul className="file-list">
          {files.map((file) => (
            <li key={`${file.name}-${file.size}`}>
              <span>{file.name}</span>
              <small>{(file.size / 1024).toFixed(1)} KB</small>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
