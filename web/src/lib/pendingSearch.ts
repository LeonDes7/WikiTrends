// Carries a search from the site header to the article page without putting it in the URL.
// The value lives in this tab's session storage and is removed as soon as the article page reads it.
const key = "wikitrends:pending-search";

export function sendPendingSearch(text: string): boolean {
  try {
    sessionStorage.setItem(key, text.slice(0, 255));
    return true;
  } catch {
    return false;
  }
}

export function takePendingSearch(): string | undefined {
  try {
    const value = sessionStorage.getItem(key);
    sessionStorage.removeItem(key);
    return value?.trim() || undefined;
  } catch {
    return undefined;
  }
}
