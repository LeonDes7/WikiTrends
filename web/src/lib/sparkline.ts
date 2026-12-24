export function buildSparklineSegments(values: readonly (number | null)[]) {
  const numbers = values.filter((v) => v !== null);
  if (!numbers.length) return [];
  const min = Math.min(...numbers),
    max = Math.max(...numbers);
  const segments: string[] = [];
  let path = "";
  function finish() {
    if (path) segments.push(path.includes("L") ? path : path + "h0.1");
    path = "";
  }
  values.forEach((v, i) => {
    if (v === null) {
      finish();
      return;
    }
    const x = values.length === 1 ? 50 : 2 + (i * 96) / (values.length - 1);
    const y = min === max ? 15 : 27 - ((v - min) * 24) / (max - min);
    path += (path ? "L" : "M") + x.toFixed(1) + " " + y.toFixed(1);
  });
  finish();
  return segments;
}
