"use client";

// Which devices are signed in and when each of them used the app (30 Dec 2026).

import { device, did, moment, ODD, place, span, type Device, type Visit } from "./words";

function Lines({ visit, deeds }: { visit: Visit; deeds?: boolean }) {
  const odd = visit.odd.map((why) => ODD[why] ?? why);
  return (
    <>
      <span>{device(visit)}</span>
      <span>{place(visit.spots, odd.length > 0)}</span>
      {deeds && <span>{did(visit)}</span>}
      {odd.length > 0 && <span className="sec-odd">{odd.join(". ")}. If this was not you, press “Sign out on all devices”.</span>}
    </>
  );
}

export default function Devices(props: { devices: Device[]; visits: Visit[]; since: number | null }) {
  const name = (visit: Visit) => visit.name || "New device";
  return (
    <>
      <section className="si-card">
        <h2>Signed in now: {props.devices.length} {props.devices.length === 1 ? "device" : "devices"}</h2>
        <ul className="sec-list" tabIndex={0} aria-label="Devices that are signed in now">
          {props.devices.map((one, i) => (
            <li key={i}>
              <b data-kind={one.odd.length ? "bad" : one.here ? "good" : undefined}>{name(one)}{one.here && " – this device"}</b>
              <time>Last used {moment(one.last)}</time>
              <span>Signed in since {moment(one.since)}</span>
              <Lines visit={one} />
            </li>
          ))}
        </ul>
      </section>
      <section className="si-card">
        <h2>Visits</h2>
        {props.since && <p>Every visit of a signed-in device since {moment(props.since)}, newest first.</p>}
        <ul className="sec-list" tabIndex={0} aria-label="Visits, newest first">
          {props.visits.map((one, i) => (
            <li key={i}>
              <b data-kind={one.odd.length ? "bad" : undefined}>{name(one)}</b>
              <time>{span(one.first, one.last)}</time>
              <Lines visit={one} deeds />
            </li>
          ))}
        </ul>
      </section>
    </>
  );
}
