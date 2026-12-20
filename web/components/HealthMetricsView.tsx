"use client";

/** System health in plain words: is the server up, is the database ready, is the work queue moving,
 *  and is AI on or off. Details sit in one table below; raw counters are under "More detail". */
import { useCallback, useEffect, useState } from "react";
import {
  fetchApi,
  fetchMetricsPrometheus,
  getSystemAlerts,
  type ApiMeta,
  type HealthzResult,
  type MetricsResult,
  type ReadyzResult,
  type SystemAlertsResult,
} from "../lib/api";
import { useRole } from "../lib/role-context";
import { DataTable, type Column } from "./table";
import { Icon } from "./icons";
import { Alert, Badge, Card, Empty, Facts, Loading, PageHead, Tiles, plainError } from "./x";

interface ObservabilityState {
  loading: boolean;
  healthzStatus: number;
  healthz: HealthzResult | null;
  readyzStatus: number;
  readyz: ReadyzResult | null;
  metrics: MetricsResult | null;
  alerts: SystemAlertsResult | null;
  prometheusText: string;
  meta: ApiMeta | null;
  errors: string[];
  lastRefreshed: string | null;
}

interface CheckRow {
  key: string;
  part: string;
  ok: boolean;
  detail: string;
}

type RouteRow = MetricsResult["http"]["by_route"][number];

const INITIAL: ObservabilityState = {
  loading: true,
  healthzStatus: 0,
  healthz: null,
  readyzStatus: 0,
  readyz: null,
  metrics: null,
  alerts: null,
  prometheusText: "",
  meta: null,
  errors: [],
  lastRefreshed: null,
};

const CHECK_COLUMNS: Column<CheckRow>[] = [
  { key: "part", label: "Part", render: (r) => <span className="u-strong">{r.part}</span>, sortValue: (r) => r.part },
  {
    key: "ok",
    label: "Status",
    render: (r) => <Badge tone={r.ok ? "ok" : "crit"}>{r.ok ? "Working" : "Problem"}</Badge>,
    sortValue: (r) => (r.ok ? 1 : 0),
  },
  { key: "detail", label: "Detail", render: (r) => r.detail, sortValue: (r) => r.detail },
];

const ROUTE_COLUMNS: Column<RouteRow>[] = [
  { key: "method", label: "Method", render: (r) => <code>{r.method}</code>, sortValue: (r) => r.method },
  { key: "path", label: "Address", render: (r) => <code>{r.path}</code>, sortValue: (r) => r.path },
  { key: "status", label: "Reply code", render: (r) => r.status_code, sortValue: (r) => r.status_code, num: true },
  { key: "count", label: "Calls", render: (r) => r.count, sortValue: (r) => r.count, num: true },
];

function buildCheckRows(state: ObservabilityState): CheckRow[] {
  const rows: CheckRow[] = [
    {
      key: "server",
      part: "Server",
      ok: Boolean(state.healthz?.healthy),
      detail: state.healthz?.healthy ? "Answering requests" : `Not answering (code ${state.healthzStatus})`,
    },
  ];
  const checks = state.readyz?.checks;
  if (checks) {
    rows.push(
      {
        key: "db",
        part: "Database",
        ok: checks.database.ok,
        detail: checks.database.ok ? `Connected (${checks.database.dialect ?? "unknown"})` : String(checks.database.error ?? "Not connected"),
      },
      {
        key: "mig",
        part: "Database layout",
        ok: checks.migrations.ok,
        detail: checks.migrations.ok
          ? `Up to date${checks.migrations.current_revision ? ` (version ${checks.migrations.current_revision})` : ""}`
          : "Needs an update",
      },
      {
        key: "files",
        part: "File storage",
        ok: checks.artifacts.ok,
        detail: checks.artifacts.ok ? "Ready" : String(checks.artifacts.error ?? "Not ready"),
      },
    );
  }
  if (state.alerts) {
    rows.push({
      key: "alerts",
      part: "Audit trail and alerts",
      ok: state.alerts.healthy,
      detail: state.alerts.healthy ? "No alerts" : `${state.alerts.alerts.length} alert(s) need a look`,
    });
  }
  return rows;
}

function aiWords(mode?: string | null): string {
  const m = (mode || "off").toLowerCase();
  if (m === "off") return "Off";
  if (m === "local") return "Local model";
  if (m === "primary_up" || m === "cloud") return "On";
  return "Limited";
}

export function HealthMetricsView() {
  const { actingUserId, setApiMeta } = useRole();
  const [state, setState] = useState<ObservabilityState>(INITIAL);

  const loadAll = useCallback(async () => {
    setState((prev) => ({ ...prev, loading: true, errors: [] }));
    const [hz, rz, mt, prom, al] = await Promise.all([
      fetchApi<HealthzResult>("/healthz", { actingUser: actingUserId }),
      fetchApi<ReadyzResult>("/readyz", { actingUser: actingUserId }),
      fetchApi<MetricsResult>("/metrics", { actingUser: actingUserId }),
      fetchMetricsPrometheus(),
      getSystemAlerts(actingUserId),
    ]);
    const latestMeta = mt.envelope?.meta ?? rz.envelope?.meta ?? hz.envelope?.meta ?? null;
    if (latestMeta) setApiMeta(latestMeta);
    const errors: string[] = [];
    if (hz.errorMessage) errors.push(`Server check: ${plainError(hz.errorMessage)}`);
    if (rz.errorMessage) errors.push(`Readiness check: ${plainError(rz.errorMessage)}`);
    if (mt.errorMessage) errors.push(`Counters: ${plainError(mt.errorMessage)}`);
    if (al.errorMessage) errors.push(`Alerts: ${plainError(al.errorMessage)}`);
    if (prom.error) errors.push(`Raw counters: ${plainError(prom.error)}`);
    setState({
      loading: false,
      healthzStatus: hz.httpStatus,
      healthz: hz.envelope?.result ?? null,
      readyzStatus: rz.httpStatus,
      readyz: rz.envelope?.result ?? null,
      metrics: mt.envelope?.result ?? null,
      alerts: al.envelope?.result ?? null,
      prometheusText: prom.text,
      meta: latestMeta,
      errors,
      lastRefreshed: new Date().toLocaleTimeString(),
    });
  }, [actingUserId, setApiMeta]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadAll();
    }, 0);
    return () => window.clearTimeout(timer);
  }, [loadAll]);

  const queue = state.metrics?.queue;
  const checkRows = buildCheckRows(state);

  return (
    <>
      <PageHead
        crumb="Advanced"
        title="System health"
        sub="Is everything running? Green means working. Refresh to check again."
        actions={
          <button type="button" className="btn btn-primary" onClick={() => void loadAll()} disabled={state.loading}>
            <Icon name="refresh" size={15} />
            {state.loading ? "Checking…" : "Check again"}
          </button>
        }
      />

      {state.errors.length > 0 && (
        <Alert title="Some checks could not run">
          {state.errors.join(" ")}
        </Alert>
      )}

      <Tiles
        label="Health summary"
        items={[
          { label: "Server", value: state.healthz?.healthy ? "Up" : state.loading ? "…" : "Down", hint: "Answers requests", icon: "activity", hue: state.healthz?.healthy ? "teal" : "pink" },
          { label: "Database", value: state.readyz?.ready ? "Ready" : state.loading ? "…" : "Not ready", hint: "Stores deals and facts", icon: "layers", hue: "sky" },
          { label: "Work queue", value: queue ? queue.depth : "…", hint: queue ? `${queue.failed} failed, ${queue.processing} running` : "Jobs waiting", icon: "clock", hue: "amber" },
          { label: "AI", value: aiWords(state.meta?.mode), hint: "Rules and people work without it", icon: "sparkles", hue: "purple" },
        ]}
      />

      <Card title="Checks" icon="check" hue="teal" extra={state.lastRefreshed ? <span className="muted">Checked at {state.lastRefreshed}</span> : null}>
        {state.loading && !state.readyz ? (
          <Loading>Checking the server…</Loading>
        ) : !state.readyz ? (
          <Empty title="No readiness payload available" icon="alert">
            The server did not answer the readiness check. Make sure it is running, then press Check again.
          </Empty>
        ) : (
          <DataTable rows={checkRows} columns={CHECK_COLUMNS} rowKey={(r) => r.key} label="Health checks" searchPlaceholder="Search checks" />
        )}
      </Card>

      <details className="hc-more">
        <summary>More detail for support staff</summary>
        {state.metrics ? (
          <>
            <Card title="Counters" icon="chart" pad>
              <Facts
                items={[
                  ["Running for", `${state.metrics.uptime_seconds} seconds`],
                  ["Requests", state.metrics.http.requests_total],
                  ["Server errors", state.metrics.http.errors_total],
                  ["Average reply time", `${state.metrics.http.latency_ms.avg} ms`],
                  ["Pages read by OCR", state.metrics.ocr.pages_total],
                  ["AI calls", state.metrics.ai.calls_total],
                  ["Engine version", state.meta?.engine_version ?? "Not available"],
                ]}
              />
            </Card>
            <Card title="Calls by address" icon="list">
              <DataTable
                rows={state.metrics.http.by_route}
                columns={ROUTE_COLUMNS}
                rowKey={(r) => `${r.method}-${r.path}-${r.status_code}`}
                label="Calls by address"
                searchPlaceholder="Search addresses"
                emptyText="No calls counted yet."
                initialSort={{ key: "count", dir: "desc" }}
              />
            </Card>
            <Card title="Raw counters (Prometheus text)" icon="file" pad>
              <pre className="code-block hc-raw">{state.prometheusText || "(empty)"}</pre>
            </Card>
          </>
        ) : (
          <Empty title="Counters not available">The server did not return its counters.</Empty>
        )}
      </details>
    </>
  );
}
