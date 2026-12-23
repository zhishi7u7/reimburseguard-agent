import {createContext, ReactNode, useContext, useMemo, useState} from "react";

type ToastKind = "success" | "error" | "info";
type Toast = {
  id: number;
  kind: ToastKind;
  message: string;
  technicalDetail?: string;
  count: number;
  expanded: boolean;
};
type ToastApi = {
  success(message: string): void;
  error(message: string, technicalDetail?: string): void;
  info(message: string): void;
};

const ToastContext = createContext<ToastApi | null>(null);

export function ToastProvider({children}: {children: ReactNode}) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const api = useMemo<ToastApi>(() => {
    const push = (kind: ToastKind, message: string, technicalDetail?: string) => {
      const id = Date.now() + Math.random();
      setToasts((current) => {
        const existing = current.find((toast) => toast.kind === kind && toast.message === message);
        if (existing) {
          return current.map((toast) =>
            toast.id === existing.id
              ? {
                  ...toast,
                  count: toast.count + 1,
                  technicalDetail: toast.technicalDetail || technicalDetail
                }
              : toast
          );
        }
        return [...current, {id, kind, message, technicalDetail, count: 1, expanded: false}].slice(-3);
      });
      window.setTimeout(() => setToasts((current) => current.filter((toast) => toast.id !== id)), 4200);
    };
    return {
      success: (message) => push("success", message),
      error: (message, technicalDetail) => push("error", message, technicalDetail),
      info: (message) => push("info", message)
    };
  }, []);

  const toggleDetail = (id: number) => {
    setToasts((current) =>
      current.map((toast) => (toast.id === id ? {...toast, expanded: !toast.expanded} : toast))
    );
  };

  return (
    <ToastContext.Provider value={api}>
      {children}
      <div className="toast-stack" aria-live="polite">
        {toasts.map((toast) => (
          <div className={`toast toast-${toast.kind}`} role="status" key={toast.id}>
            <div className="toast-message">
              {toast.message}
              {toast.count > 1 && <b> ×{toast.count}</b>}
            </div>
            {toast.kind === "error" && toast.technicalDetail && (
              <>
                <button className="toast-detail-toggle" type="button" onClick={() => toggleDetail(toast.id)}>
                  技术详情
                </button>
                {toast.expanded && <pre>{toast.technicalDetail}</pre>}
              </>
            )}
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast() {
  const context = useContext(ToastContext);
  if (!context) throw new Error("useToast must be used inside ToastProvider");
  return context;
}
