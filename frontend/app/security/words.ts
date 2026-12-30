// What the server's lists on /login say, in plain words (30 Dec 2026). Times are India time, 12 hours.

/** What the server keeps about one visit of a signed-in device. */
export type Visit = {
  name: string; // of the owner's own devices only
  here: boolean;
  with: string; // the browser's own description
  spots: string[][]; // address, city, country, network number; the newest last
  pages: string[];
  read: string[]; // the parts of the app it asked for
  sent: string[]; // every call that was not only reading, "POST /api/…"
  says: Record<string, string>; // what components/DeviceFacts.tsx sent
  odd: string[];
  first: number;
  last: number;
  calls: number;
};
export type Device = Visit & { since: number };

const clock = (time: Date, date: boolean) =>
  time
    .toLocaleString("en-IN", { ...(date && { day: "numeric", month: "short" }), hour: "numeric", minute: "2-digit", hour12: true, timeZone: "Asia/Kolkata" })
    .replace(/[ap]m$/i, (half) => half.toUpperCase());

/** Unix seconds as "30 Dec, 12:54 AM". */
export const moment = (at: number) => clock(new Date(at * 1000), true);

/** "30 Dec, 7:52 PM to 8:05 PM", or one time for a short visit. */
export function span(first: number, last: number): string {
  const [from, to] = [new Date(first * 1000), new Date(last * 1000)];
  const day = (time: Date) => time.toLocaleDateString("en-IN", { timeZone: "Asia/Kolkata" });
  return last - first < 60 ? clock(from, true) : `${clock(from, true)} to ${clock(to, day(from) !== day(to))}`;
}

const NAMES: Record<string, string> = { Edg: "Edge", OPR: "Opera", SamsungBrowser: "Samsung browser" };

/** What a browser says about itself, in a few words. */
export function browser(text: string, touch = false, version = false): string {
  if (!text.startsWith("Mozilla/") || text.includes("Headless")) return "A program, not a browser";
  const name = ["Edg", "OPR", "SamsungBrowser", "Firefox", "Chrome", "Safari"].find((n) => text.includes(`${n}/`)) ?? "Browser";
  const said = ["Android", "iPhone", "iPad", "Windows", "Mac OS", "Linux"].find((n) => text.includes(n));
  // A phone that asks for the desktop site calls itself a Linux computer. Its touch screen gives it away.
  const system = touch && said === "Linux" ? "Android" : said;
  const number = version ? text.match(new RegExp(`${name}/(\\d+)`))?.[1] : undefined;
  return `${NAMES[name] ?? name}${number ? ` ${number}` : ""}${system ? ` on ${system}` : ""}`;
}

/** "Firefox 162 on Android, phone, 412x915". */
export function device(visit: Visit): string {
  const { touch, screen, model } = visit.says;
  const short = Math.min(...(screen || "").split("x").map(Number));
  const kind = !short ? "" : Number(touch) && short < 600 ? "phone" : Number(touch) && !/Windows|Mac OS/.test(visit.with) ? "tablet" : "computer";
  return [browser(visit.with, Number(touch) > 0, true), kind, model, screen].filter(Boolean).join(", ");
}

// The networks an Indian phone or home line is most likely in.
const NETS: Record<string, string> = { "55836": "Jio", "45609": "Airtel", "24560": "Airtel", "9498": "Airtel", "38266": "Vi", "55410": "Vi", "9829": "BSNL", "24309": "ACT", "18209": "ACT" };

/** "Bengaluru, Jio, 203.0.113.7"; the country too when it is not India. */
function where([address, city, country, net]: string[]): string {
  let land = "";
  if (country && country !== "IN") {
    try {
      land = new Intl.DisplayNames(["en"], { type: "region" }).of(country) ?? country;
    } catch {
      land = country;
    }
  }
  return [city, land, net && (NETS[net] ?? `network ${net}`), address].filter(Boolean).join(", ");
}

/** The newest address of a visit, or every one when something about the visit is odd. */
export function place(spots: string[][], all: boolean): string {
  if (all) return [...spots].reverse().map(where).join("; ");
  const more = spots.length - 1;
  return spots.length ? where(spots[more]) + (more ? `, and ${more} more ${more > 1 ? "addresses" : "address"}` : "") : "";
}

/** "/premium-strategies" as "Premium strategies". */
export function pages(paths: string[]): string {
  const names = [...new Set(paths.map((path) => path.split("/")[1] || "start page"))].map((name) => name.replace(/[-_]/g, " ").replace(/^./, (c) => c.toUpperCase()));
  return names.length > 5 ? `${names.slice(0, 5).join(", ")} and ${names.length - 5} more` : names.join(", ");
}

/** What a visit did: the pages it opened (a program opens none: then the parts it read) and whether it sent anything. */
export function did(visit: Visit): string {
  const sent = visit.sent.map((call) => call.replace(/^[A-Z]+ \/(api\/)?/, ""));
  const looked = visit.pages.length ? pages(visit.pages) : visit.read.length ? `Read: ${visit.read.join(", ")}` : "";
  const changed = sent.length ? `Sent: ${sent.slice(0, 4).join(", ")}${sent.length > 4 ? ` and ${sent.length - 4} more` : ""}` : "Only looked, sent nothing";
  return [looked, changed].filter(Boolean).join(". ");
}

/** Why a visit needs a look. */
export const ODD: Record<string, string> = {
  browser: "The same sign-in in another browser",
  device: "Your own device’s mark is missing",
  country: "From another country than before",
  direct: "Not through the website",
  "signed out": "Used after it was signed out",
};
