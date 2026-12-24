import {useEffect, useState} from "react";
import {Link} from "react-router-dom";
import {useMutation, useQuery, useQueryClient} from "@tanstack/react-query";
import {Bell, CheckCheck, UserRound} from "lucide-react";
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
  useEffect(() => subscribeActor(setLocalActor), []);
  return (
    <label className="role-switch" title="切换操作身份；请求会携带 X-Actor-Role 和 X-Actor-Name 请求头">
      <UserRound size={14} aria-hidden="true" />
      <span>身份</span>
      <select
        aria-label="当前操作身份"
        value={actor.role}
        onChange={(event) => setLocalActor(setActor(event.target.value as ActorRole))}
      >
        {ROLE_LABELS.map(([value, label]) => (
          <option key={value} value={value}>{label}</option>
        ))}
      </select>
    </label>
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
