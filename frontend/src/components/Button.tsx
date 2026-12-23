import type {ButtonHTMLAttributes, ReactNode} from "react";
import {Loader2} from "lucide-react";

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "ghost" | "danger";
  loading?: boolean;
  icon?: ReactNode;
};

export function Button({children, variant = "primary", loading = false, icon, disabled, ...props}: ButtonProps) {
  return (
    <button className={`btn btn-${variant}`} disabled={disabled || loading} {...props}>
      {loading ? <Loader2 className="spin" size={16} aria-hidden="true" /> : icon}
      <span>{children}</span>
    </button>
  );
}
