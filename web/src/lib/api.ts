const BASE = ((import.meta.env.VITE_API_URL as string | undefined) ?? "").replace(/\/$/, "");

let tokenGetter: () => Promise<string | null> = async () => null;
let onUnauthorized: () => void = () => {};

export function configureApi(getToken: () => Promise<string | null>, unauthorized: () => void) {
  tokenGetter = getToken;
  onUnauthorized = unauthorized;
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

function messageFrom(body: unknown, status: number): string {
  if (body && typeof body === "object" && "detail" in body) {
    const d = (body as { detail: unknown }).detail;
    if (typeof d === "string") return d;
    if (Array.isArray(d) && d[0]?.msg) {
      const field = Array.isArray(d[0].loc) ? d[0].loc.slice(-1)[0] : "";
      return `${field ? field + ": " : ""}${String(d[0].msg).replace(/^Value error, /, "")}`;
    }
  }
  return status >= 500 ? "The server had a problem. Try again in a moment." : `Request failed (${status})`;
}

export async function api<T = unknown>(
  path: string,
  init: RequestInit & { json?: unknown; auth?: boolean } = {},
): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.auth !== false) {
    const token = await tokenGetter();
    if (token) headers.set("Authorization", `Bearer ${token}`);
  }
  let body = init.body;
  if (init.json !== undefined) {
    headers.set("Content-Type", "application/json");
    body = JSON.stringify(init.json);
  }
  let res: Response;
  try {
    res = await fetch(`${BASE}/api/v1${path}`, { ...init, headers, body });
  } catch {
    throw new ApiError(0, "Can't reach the server. Check the internet connection.");
  }
  if (res.status === 401 && init.auth !== false) onUnauthorized();
  if (res.status === 204) return undefined as T;
  const ct = res.headers.get("content-type") ?? "";
  const data = ct.includes("application/json") ? await res.json() : await res.text();
  if (!res.ok) throw new ApiError(res.status, messageFrom(data, res.status));
  return data as T;
}

export async function download(path: string, filename: string) {
  const token = await tokenGetter();
  const res = await fetch(`${BASE}/api/v1${path}`, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
  if (!res.ok) throw new ApiError(res.status, "Download failed");
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export const apiUrl = (path: string) => `${BASE}/api/v1${path}`;
