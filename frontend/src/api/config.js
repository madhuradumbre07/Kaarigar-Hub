export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || ""
).trim().replace(/\/+$/, "");

export function apiUrl(path) {
  if (/^https?:\/\//i.test(path)) return path;
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  return `${API_BASE_URL}${normalizedPath}`;
}

export function resolveMediaUrl(image, fallback = "") {
  if (typeof image !== "string" || !image.trim()) return fallback;
  if (/^https?:\/\//i.test(image)) return image;
  if (image.startsWith("/")) return apiUrl(image);
  return apiUrl(`/${image}`);
}
