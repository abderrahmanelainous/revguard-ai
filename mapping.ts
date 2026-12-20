export function project(m: number[], w: number, h: number) {
  return [m[0], m[1], m[2], m[3], m[4] * w, m[5] * h].join(",");
}
export function approved(rows: { status: string }[]) {
  return (
    rows.length > 0 &&
    rows.every((i) => ["approved", "rejected"].includes(i.status))
  );
}
