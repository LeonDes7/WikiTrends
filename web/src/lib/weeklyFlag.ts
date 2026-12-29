export const weeklyEnabled = (flag: string | undefined) => flag === "1";
export function weeklyHeaders(template: string, enabled: boolean) {
  return enabled
    ? template.replace(
        "connect-src 'self';",
        "connect-src 'self' https://wikimedia.org https://en.wikipedia.org;",
      )
    : template;
}
