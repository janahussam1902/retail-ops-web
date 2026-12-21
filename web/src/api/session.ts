/**
 * Who is signed in and which branch they are working at. The token lives in memory only,
 * as on the till screens: a reload asks for the password again.
 */
export interface Branch {
  id: number;
  code: string;
  name: string;
  kind: "branch" | "warehouse";
}

export interface SessionState {
  token: string | null;
  email: string;
  role: "admin" | "operator" | "viewer" | "";
  branches: Branch[];
  /** null = all branches the user may see */
  locationId: number | null;
}

let state: SessionState = { token: null, email: "", role: "", branches: [], locationId: null };
const listeners = new Set<() => void>();

export const session = {
  get: () => state,
  set(patch: Partial<SessionState>) {
    state = { ...state, ...patch };
    if (patch.locationId !== undefined) {
      try {
        localStorage.setItem("locationId", JSON.stringify(patch.locationId));
      } catch {
        /* the branch is then picked again next time */
      }
    }
    listeners.forEach((l) => l());
  },
  subscribe(listener: () => void) {
    listeners.add(listener);
    return () => listeners.delete(listener);
  },
  rememberedLocation(): number | null {
    try {
      return JSON.parse(localStorage.getItem("locationId") ?? "null");
    } catch {
      return null;
    }
  },
  signOut() {
    state = { ...state, token: null };
    listeners.forEach((l) => l());
  },
};

/** The branch a sale, stock move or expense belongs to: the chosen one, else the first branch. */
export function workingLocation(): number {
  const s = session.get();
  const id = s.locationId ?? s.branches.find((b) => b.kind === "branch")?.id ?? s.branches[0]?.id;
  if (!id) throw new Error("no branch is assigned to this account");
  return id;
}
