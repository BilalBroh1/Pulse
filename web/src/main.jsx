import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity,
  ArrowUpRight,
  Globe,
  Wallet,
  Boxes,
  FlaskConical,
  Download,
  CheckCircle2,
  TriangleAlert,
  Bell,
  Cpu,
  ChartSpline,
} from "lucide-react";
import "@fontsource-variable/inter";
import "./style.css";

const meta = {
  gateway: ["API Gateway", Globe, "#62dded"],
  payments: ["Payments", Wallet, "#ae93ff"],
  inventory: ["Inventory", Boxes, "#f7ba65"],
};
const clock = (t) => new Date(t).toLocaleTimeString("en-GB");
const latest = (s) => s.history.at(-1);
const state = (s) => (s.age > 8 ? "stale" : latest(s).state);

function Card({ s }) {
  const [name, Icon, color] = meta[s.service];
  const current = state(s);
  return (
    <section>
      <div className="row">
        <h3>
          <Icon style={{ color }} />
          {name}
        </h3>
        <span className={"pill " + current}>{current}</span>
      </div>
      <div className="metrics">
        {[
          ["Uptime", Number(s.uptime).toFixed(2) + "%"],
          ["P95", s.p95 + " ms"],
          ["Errors", s.errors],
        ].map(([label, value]) => (
          <div key={label}>
            {label}
            <b>{value}</b>
          </div>
        ))}
      </div>
      <div className="strip">
        {Array.from({ length: 60 }, (_, i) => {
          const h = s.history[i + s.history.length - 60];
          return (
            <i
              key={i}
              className={h?.state}
              title={
                h
                  ? clock(h.checked) +
                    " · " +
                    (h.code || "Timeout") +
                    " · " +
                    h.ms +
                    " ms"
                  : "No observation"
              }
            />
          );
        })}
      </div>
      <div className="row caption">
        <span>{s.checks} checks · last hour</span>
        <span>
          {latest(s).code || "Timeout"} · {latest(s).ms} ms
        </span>
      </div>
    </section>
  );
}

function Graph({ services }) {
  const max = Math.max(
    200,
    ...services.flatMap((s) =>
      s.history.map((h) => Math.ceil(h.ms / 200) * 200),
    ),
  );
  return (
    <section>
      <div className="row">
        <h3>
          <ChartSpline />
          Response time
        </h3>
        <small>Last 60 checks</small>
      </div>
      <div className="legend">
        {services.map((s) => (
          <span key={s.service} style={{ color: meta[s.service][2] }}>
            ● {meta[s.service][0]}
          </span>
        ))}
      </div>
      <svg className="plot" viewBox="0 0 630 180">
        {[0, 1, 2, 3, 4].map((i) => (
          <g key={i}>
            <text x="0" y={15 + i * 39}>
              {max - (i * max) / 4} ms
            </text>
            <path
              d={`M58 ${11 + i * 39} H625`}
              stroke="#293542"
              strokeDasharray="4 4"
            />
          </g>
        ))}
        {services.map((s) => {
          const points = s.history.map((h, i) => [
            625 - (s.history.length - i - 1) * 9.6,
            167 - (156 * h.ms) / max,
          ]);
          return (
            <g key={s.service} color={meta[s.service][2]}>
              <polyline
                fill="none"
                stroke="currentColor"
                strokeWidth="2.5"
                points={points.join(" ")}
              />
              <circle
                fill="currentColor"
                cx={points.at(-1)[0]}
                cy={points.at(-1)[1]}
                r="4"
              />
            </g>
          );
        })}
      </svg>
    </section>
  );
}

function Simulator({ services }) {
  const [target, setTarget] = useState("payments"),
    [msg, setMsg] = useState(""),
    [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!msg) return;
    const timer = setTimeout(() => setMsg(""), 6000);
    return () => clearTimeout(timer);
  }, [msg]);
  async function trigger(mode) {
    setBusy(true);
    try {
      const res = await fetch("/api/simulate/" + target + "/" + mode, {
        method: "POST",
      });
      if (!res.ok) throw Error();
      setMsg(
        meta[target][0] +
          (mode === "healthy"
            ? " restored. Waiting for checks."
            : " · " + mode + " enabled for 60s."),
      );
    } catch {
      setMsg("Simulator unavailable. Check the targets container.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="sim">
      <h3>
        <FlaskConical />
        Failure simulator
      </h3>
      <p>Inject a fault for 60 seconds or restore early.</p>
      <select
        aria-label="Select service"
        value={target}
        onChange={(e) => {
          setTarget(e.target.value);
          setMsg("");
        }}
      >
        {services.map((s) => (
          <option value={s.service} key={s.service}>
            {meta[s.service][0]}
          </option>
        ))}
      </select>
      <div className="buttons">
        <button disabled={busy} onClick={() => trigger("outage")}>
          HTTP 503
        </button>
        <button disabled={busy} onClick={() => trigger("slow")}>
          High latency
        </button>
      </div>
      <button
        disabled={busy}
        className="restore"
        onClick={() => trigger("healthy")}
      >
        Restore service
      </button>
      <small role="status">
        {msg || "Two consecutive checks confirm a change."}
      </small>
    </section>
  );
}

function Incidents({ incidents }) {
  return (
    <section>
      <div className="row">
        <h3>
          <TriangleAlert />
          Incident reports
        </h3>
        <small>Latest 100</small>
      </div>
      <div className="list">
        {!incidents.length && <p>No incidents recorded.</p>}
        {incidents.map((i) => (
          <div className="event" key={i.id}>
            <div>
              <strong>{meta[i.service][0]}</strong>
              <small>
                {new Date(i.started).toLocaleDateString()} · {clock(i.started)}{" "}
                · {i.cause}
              </small>
            </div>
            <span className={"pill " + (i.resolved ? "healthy" : "down")}>
              {i.resolved ? "Resolved" : "Open"}
            </span>
            <a
              aria-label={"Download report " + i.id}
              href={"/api/incidents/" + i.id + "/report"}
            >
              <Download />
            </a>
          </div>
        ))}
      </div>
    </section>
  );
}

function App() {
  const [data, setData] = useState(),
    [offline, setOffline] = useState(false);
  useEffect(() => {
    let timer;
    async function refresh() {
      try {
        const res = await fetch("/api/dashboard", {
          signal: AbortSignal.timeout(4000),
        });
        if (!res.ok) throw Error();
        setData(await res.json());
        setOffline(false);
      } catch {
        setOffline(true);
      }
      timer = setTimeout(refresh, 1500);
    }
    refresh();
    return () => clearTimeout(timer);
  }, []);
  const services = data?.services || [];
  const open = data?.incidents.filter((i) => !i.resolved) || [];
  const stale = offline || services.some((s) => state(s) === "stale");
  const message = stale
    ? "Monitoring interrupted"
    : services.length < 3
      ? "Starting probes…"
      : open.length
        ? open.length + " active incident" + (open.length === 1 ? "" : "s")
        : services.some((s) => state(s) !== "healthy")
          ? "Verifying anomaly"
          : "All systems operational";
  const host = location.hostname;
  return (
    <>
      <header>
        <nav>
          <b>
            <Activity />
            Pulse
          </b>
          <span>Service monitoring</span>
          <a
            href={"http://" + host + ":9090/alerts"}
            target="_blank"
            rel="noreferrer"
          >
            Prometheus <ArrowUpRight />
          </a>
          <a
            href={"http://" + host + ":3301/d/pulse"}
            target="_blank"
            rel="noreferrer"
          >
            Grafana <ArrowUpRight />
          </a>
        </nav>
      </header>
      <main>
        <div className="row title">
          <div>
            <h1>Service overview</h1>
            <p>Local sandbox · HTTP probes every 2 seconds</p>
          </div>
          <strong
            role="alert"
            className={message.startsWith("All") ? "healthy" : "down"}
          >
            {message.startsWith("All") ? <CheckCircle2 /> : <TriangleAlert />}
            {message}
          </strong>
        </div>
        {services.length === 3 && (
          <>
            <div className="cards">
              {services.map((s) => (
                <Card key={s.service} s={s} />
              ))}
            </div>
            <div className="split">
              <Graph services={services} />
              <Simulator services={services} />
            </div>
            <section className="health">
              <h3>
                <Cpu />
                System health
              </h3>
              {Object.entries(data.health).map(([k, v]) => (
                <div key={k}>
                  {k}
                  <meter value={v} max="100" high="85" optimum="20" />
                  {v}%
                </div>
              ))}
            </section>
            <div className="split">
              <Incidents incidents={data.incidents} />
              <section>
                <h3>
                  <Bell />
                  Alert feed
                </h3>
                <div className="list" aria-live="polite">
                  {!data.alerts.length && <p>Waiting for alert events.</p>}
                  {data.alerts.map((a) => (
                    <div className="event" key={a.id}>
                      <small>{clock(a.sent)}</small>
                      {a.message}
                    </div>
                  ))}
                </div>
              </section>
            </div>
          </>
        )}
      </main>
    </>
  );
}
createRoot(document.getElementById("root")).render(<App />);
