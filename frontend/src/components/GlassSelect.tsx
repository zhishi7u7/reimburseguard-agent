import {Check, ChevronDown} from "lucide-react";
import {useEffect, useMemo, useRef, useState, type ReactNode} from "react";

export type GlassSelectOption = {
  value: string;
  label: string;
  disabled?: boolean;
};

type GlassSelectProps = {
  value: string;
  options: GlassSelectOption[];
  onChange: (value: string) => void;
  ariaLabel?: string;
  placeholder?: string;
  disabled?: boolean;
  prefix?: ReactNode;
  compact?: boolean;
  align?: "left" | "right";
  className?: string;
};

/**
 * Accessible custom select with a tinted-glass menu. A visually hidden native
 * select keeps form semantics and automated testing compatibility.
 */
export function GlassSelect({
  value,
  options,
  onChange,
  ariaLabel = "",
  placeholder = "请选择",
  disabled = false,
  prefix,
  compact = false,
  align = "left",
  className = ""
}: GlassSelectProps) {
  const [open, setOpen] = useState(false);
  const [highlighted, setHighlighted] = useState(-1);
  const rootRef = useRef<HTMLDivElement | null>(null);
  const triggerRef = useRef<HTMLButtonElement | null>(null);
  const selectedIndex = useMemo(() => options.findIndex((item) => item.value === value), [options, value]);
  const selected = selectedIndex >= 0 ? options[selectedIndex] : null;

  useEffect(() => {
    if (!open) return;
    const handlePointer = (event: PointerEvent) => {
      if (!rootRef.current?.contains(event.target as Node)) setOpen(false);
    };
    const handleKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setOpen(false);
        triggerRef.current?.focus();
      }
    };
    document.addEventListener("pointerdown", handlePointer);
    document.addEventListener("keydown", handleKey);
    return () => {
      document.removeEventListener("pointerdown", handlePointer);
      document.removeEventListener("keydown", handleKey);
    };
  }, [open]);

  useEffect(() => {
    if (open) setHighlighted(selectedIndex >= 0 ? selectedIndex : options.findIndex((item) => !item.disabled));
  }, [open, options, selectedIndex]);

  const choose = (index: number) => {
    const option = options[index];
    if (!option || option.disabled) return;
    onChange(option.value);
    setOpen(false);
    triggerRef.current?.focus();
  };

  const move = (step: number) => {
    if (!options.length) return;
    let next = highlighted;
    for (let attempt = 0; attempt < options.length; attempt += 1) {
      next = (next + step + options.length) % options.length;
      if (!options[next].disabled) {
        setHighlighted(next);
        return;
      }
    }
  };

  return (
    <div
      className={`glass-select ${compact ? "glass-select-compact" : ""} ${className}`.trim()}
      ref={rootRef}
      data-glass="true"
    >
      <select
        aria-label={ariaLabel || undefined}
        className="glass-select-native"
        disabled={disabled}
        tabIndex={-1}
        value={value}
        onChange={(event) => onChange(event.target.value)}
      >
        {options.map((option) => (
          <option key={option.value} value={option.value} disabled={option.disabled}>
            {option.label}
          </option>
        ))}
      </select>
      <button
        aria-expanded={open}
        aria-haspopup="listbox"
        aria-label={ariaLabel ? `${ariaLabel}：${selected?.label || placeholder}` : undefined}
        className="glass-select-trigger"
        disabled={disabled}
        ref={triggerRef}
        type="button"
        onClick={() => setOpen((current) => !current)}
        onKeyDown={(event) => {
          if (event.key === "ArrowDown" || event.key === "ArrowUp") {
            event.preventDefault();
            if (!open) {
              setOpen(true);
              return;
            }
            move(event.key === "ArrowDown" ? 1 : -1);
          } else if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            if (!open) setOpen(true);
            else if (highlighted >= 0) choose(highlighted);
          }
        }}
      >
        <span className="glass-select-value">
          {prefix}
          <span>{selected?.label || placeholder}</span>
        </span>
        <ChevronDown aria-hidden="true" className={open ? "is-open" : ""} size={15} />
      </button>
      {open && (
        <div
          aria-label={ariaLabel || "选项"}
          className={`glass-select-menu ${align === "right" ? "glass-select-menu-right" : ""}`}
          role="listbox"
        >
          {options.map((option, index) => (
            <button
              aria-disabled={option.disabled || undefined}
              aria-selected={option.value === value}
              className="glass-select-option"
              disabled={option.disabled}
              key={option.value}
              role="option"
              type="button"
              onMouseEnter={() => setHighlighted(index)}
              onClick={() => choose(index)}
            >
              <span>{option.label}</span>
              {option.value === value && <Check aria-hidden="true" size={15} />}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
