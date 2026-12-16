export async function fetchJson(path, params = {}, signal) {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") {
      query.set(key, String(value));
    }
  }
  const url = query.size ? `${path}?${query}` : path;
  const response = await fetch(url, { signal });
  if (!response.ok) {
    let detail = "";
    try {
      detail = (await response.json()).message ?? "";
    } catch {
      // Non-JSON error body; fall back to the status code.
    }
    throw new Error(detail || `Request failed (HTTP ${response.status})`);
  }
  return response.json();
}

export function logoUrl(team) {
  return team?.id && team.hasLogo ? `/api/teams/${team.id}/logo` : null;
}
