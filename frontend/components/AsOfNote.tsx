"use client";

// Over a list that still shows the last visit's answer (lib/lastAnswer.ts): from when it is.
const IST = { timeZone: "Asia/Kolkata" } as const;
function when(at: number): string {
  const day = (ms: number) => new Date(ms).toLocaleDateString("en-GB", { ...IST, day: "numeric", month: "short" });
  const time = new Date(at).toLocaleTimeString("en-GB", { ...IST, hour: "2-digit", minute: "2-digit" });
  return day(at) === day(Date.now()) ? `${time} today` : `${day(at)}, ${time}`;
}

export default function AsOfNote({ at, failed }: { at: number | null; failed?: boolean }) {
  if (at === null) return null;
  return (
    <div role="status" style={{ padding: "8px 12px", borderRadius: 9, border: "1px solid var(--panel-border)", background: "var(--canvas-soft)", color: "var(--text-muted)", fontSize: 12.5 }}>
      <b style={{ color: "var(--text)" }}>{`From your last visit, ${when(at)} IST.`}</b>{failed ? " The new figures could not be read." : " The new figures are loading."}
    </div>
  );
}
