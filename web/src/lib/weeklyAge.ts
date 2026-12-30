export function stale(published: string, now = Date.now()) {
  return now - Date.parse(published) > 192 * 3600000;
}
