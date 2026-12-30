// The calls of the sign-in form and of the Security page (30 Dec 2026). The server checks and decides; the browser only asks.

export type What = "code" | "questions" | "login" | "logout" | "change";

/** null when it worked, otherwise what to tell the person. */
export async function send(what: What, body: object): Promise<string | null> {
  try {
    const res = await fetch(`/api/auth/${what}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (res.ok) return null;
    const answer = await res.json().catch(() => null);
    return typeof answer?.detail === "string" ? answer.detail : "The server did not answer. Try again in a minute.";
  } catch {
    return "No connection to the server. Check your internet and try again.";
  }
}
