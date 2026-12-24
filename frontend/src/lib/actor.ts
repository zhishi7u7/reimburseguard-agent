export type ActorRole = "employee" | "reviewer" | "admin";
export type Actor = {role: ActorRole; name: string};

export const ROLE_NAMES: Record<ActorRole, string> = {
  employee: "员工",
  reviewer: "财务复核",
  admin: "财务管理员"
};

function initialActor(): Actor {
  if (typeof window === "undefined") return {role: "admin", name: ROLE_NAMES.admin};
  const role = (window.localStorage.getItem("rg_role") || "admin") as ActorRole;
  const safeRole: ActorRole = ["employee", "reviewer", "admin"].includes(role) ? role : "admin";
  return {role: safeRole, name: window.localStorage.getItem("rg_actor") || ROLE_NAMES[safeRole]};
}

let currentActor: Actor = initialActor();

export function getActor(): Actor {
  return currentActor;
}

export function setActor(role: ActorRole, name?: string): Actor {
  currentActor = {role, name: (name || ROLE_NAMES[role]).trim() || ROLE_NAMES[role]};
  if (typeof window !== "undefined") {
    window.localStorage.setItem("rg_role", currentActor.role);
    window.localStorage.setItem("rg_actor", currentActor.name);
    window.dispatchEvent(new CustomEvent("rg-actor-changed", {detail: currentActor}));
  }
  return currentActor;
}

export function subscribeActor(listener: (actor: Actor) => void): () => void {
  if (typeof window === "undefined") return () => undefined;
  const handler = (event: Event) => listener((event as CustomEvent<Actor>).detail || getActor());
  window.addEventListener("rg-actor-changed", handler);
  return () => window.removeEventListener("rg-actor-changed", handler);
}

export function actorHeaders(headers?: HeadersInit): Record<string, string> {
  const base = headers instanceof Headers
    ? Object.fromEntries(headers.entries())
    : Array.isArray(headers)
      ? Object.fromEntries(headers)
      : {...(headers || {})} as Record<string, string>;
  return {
    "X-Actor-Role": currentActor.role,
    "X-Actor-Name": encodeURIComponent(currentActor.name),
    ...base
  };
}
