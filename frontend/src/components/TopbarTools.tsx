import {useEffect, useRef, useState} from "react";
import {Link} from "react-router-dom";
import {useMutation, useQuery, useQueryClient} from "@tanstack/react-query";
import {Bell, Check, CheckCheck, ChevronDown, UserRound} from "lucide-react";
import {api} from "../lib/apiClient";
import {getActor, setActor, subscribeActor, type ActorRole} from "../lib/actor";
import type {NotificationItem} from "../types";

const ROLE_LABELS: Array<[ActorRole, string]> = [
  ["employee", "员工"],
  ["reviewer", "财务复核"],
  ["admin", "财务管理员"]
];

export function RoleSwitch() {
  const [actor, setLocalActor] = useState(getActor());
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement | null>(null);
  useEffect(() => subscribeActor(setLocalActor), []);
  useEffect(() => {
    if (!open) return;
    const handlePointer = (event: PointerEvent) => {
      if (!rootRef.current?.contains(event.target as Node)) setOpen(false);
    };
    const handleKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("pointerdown", handlePointer);
    document.addEventListener("keydown", handleKey);
    return () => {
      document.removeEventListener("pointerdown", handlePointer);
      document.removeEventListener("keydown", handleKey);
    };
  }, [open]);
  return (
    <div className="role-switch" data-glass="true" ref={rootRef}>
      <button
        aria-expanded={open}
        aria-haspopup="menu"
        aria-label={`当前操作身份：${ROLE_LABELS.find(([value]) => value === actor.role)?.[1] || actor.role}`}
        className="role-switch-trigger"
        type="button"
        onClick={() => setOpen((value) => !value)}
      >
        <UserRound size={14} aria-hidden="true" />
        <span className="role-switch-label">身份</span>
        <strong>{ROLE_LABELS.find(([value]) => value === actor.role)?.[1] || actor.role}</strong>
        <ChevronDown aria-hidden="true" className={open ? "is-open" : ""} size={14} />
      </button>
      {open && (
        <div aria-label="切换操作身份" className="role-switch-menu" role="menu">
          {ROLE_LABELS.map(([value, label]) => (
            <button
              aria-checked={actor.role === value}
              className="role-switch-option"
              key={value}
              role="menuitemradio"
              type="button"
              onClick={() => {
                setLocalActor(setActor(value as ActorRole));
                setOpen(false);
              }}
            >
              <span>{label}</span>
              {actor.role === value && <Check aria-hidden="true" size={15} />}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

function notificationIcon(item: NotificationItem) {
  if (item.level === "error") return "!";
  if (item.level === "warning") return "?";
  if (item.level === "success") return "✓";
  return "i";
}

export function NotificationBell() {
  const [open, setOpen] = useState(false);
  const queryClient = useQueryClient();
  const notifications = useQuery({
    queryKey: ["notifications"],
    queryFn: api.notifications,
    refetchInterval: open ? 5000 : 15000
  });
  const readMutation = useMutation({
    mutationFn: (id: string) => api.markNotificationRead(id),
    onSuccess: () => queryClient.invalidateQueries({queryKey: ["notifications"]})
  });
  const readAllMutation = useMutation({
    mutationFn: () => api.markAllNotificationsRead(),
    onSuccess: () => queryClient.invalidateQueries({queryKey: ["notifications"]})
  });
  const items = notifications.data?.items || [];
  const unread = notifications.data?.unread_count || 0;
  return (
    <div className="notification-wrap">
      <button
        aria-label={`通知中心，${unread} 条未读`}
        className="notification-bell"
        type="button"
        onClick={() => setOpen((value) => !value)}
      >
        <Bell size={17} aria-hidden="true" />
        {unread > 0 && <span className="notification-badge">{unread > 99 ? "99+" : unread}</span>}
      </button>
      {open && (
        <div className="notification-popover" role="dialog" aria-label="通知中心">
          <div className="notification-popover-head">
            <div>
              <strong>通知中心</strong>
              <small>{unread} 条未读 · 风险、任务、申诉提醒</small>
            </div>
            <button
              className="btn btn-ghost btn-inline"
              type="button"
              disabled={!unread || readAllMutation.isPending}
              onClick={() => readAllMutation.mutate()}
            >
              <CheckCheck size={14} /> 全部已读
            </button>
          </div>
          <div className="notification-list">
            {items.length === 0 && <p className="muted notification-empty">暂无通知</p>}
            {items.map((item) => {
              const content = (
                <>
                  <span className={`notification-level notification-level-${item.level}`}>{notificationIcon(item)}</span>
                  <span className="notification-copy">
                    <strong>{item.title}</strong>
                    {item.message && <small>{item.message}</small>}
                    <time>{item.created_at.slice(0, 16).replace("T", " ")}</time>
                  </span>
                </>
              );
              const target = item.link || (item.document_id ? `/documents/${item.document_id}` : "/tasks");
              return (
                <Link
                  className={`notification-item ${item.read ? "is-read" : ""}`}
                  key={item.id}
                  to={target}
                  onClick={() => {
                    if (!item.read) readMutation.mutate(item.id);
                    setOpen(false);
                  }}
                >
                  {content}
                </Link>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
