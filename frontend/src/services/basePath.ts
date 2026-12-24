/**
 * Prefix root-relative URLs ("/api/...", "/static/...") with the Vite `base`
 * (e.g. "/master_chef/" when deployed under a sub-path; "/" in local dev).
 */
export function withBase(path: string): string {
  if (!path.startsWith("/") || path.startsWith("//")) {
    return path;
  }
  const base = (import.meta.env?.BASE_URL || "/").replace(/\/+$/, "");
  if (base && (path === base || path.startsWith(`${base}/`))) {
    return path;
  }
  return `${base}${path}`;
}

/** Remove the Vite `base` prefix from a browser pathname (inverse of `withBase`). */
export function stripBase(pathname: string): string {
  const base = (import.meta.env?.BASE_URL || "/").replace(/\/+$/, "");
  if (base && pathname === base) {
    return "/";
  }
  if (base && pathname.startsWith(`${base}/`)) {
    return pathname.slice(base.length);
  }
  return pathname;
}
