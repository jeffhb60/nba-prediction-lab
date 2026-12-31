import { chartColors, useTheme } from "./theme";
import { useEffect, useRef } from "react";
import type { ModelPerformance } from "./analyticsContracts";

export function AnalyticsChart({
  models,
  kind,
}: {
  models: ModelPerformance[];
  kind: "calibration" | "rolling";
}) {
  const { theme } = useTheme();
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const colors = chartColors(theme);
    const el = ref.current;
    if (!el) return;
    let disposed = false,
      cleanup: (() => void) | undefined;
    void import("plotly.js-basic-dist-min")
      .then(({ default: P }) => {
        if (disposed) return;
        cleanup = () => P.purge(el);
        const traces: unknown[] = models.map((m, i) =>
          kind === "calibration"
            ? {
                type: "scatter",
                mode: "lines+markers",
                name: m.model.version,
                x: m.calibration
                  .filter((b) => b.n > 0)
                  .map((b) => b.mean_probability),
                y: m.calibration
                  .filter((b) => b.n > 0)
                  .map((b) => b.observed_rate),
                text: m.calibration
                  .filter((b) => b.n > 0)
                  .map((b) => "n=" + b.n),
                line: { color: i === 0 ? colors.primary : colors.secondary },
                marker: { size: 7 },
              }
            : {
                type: "scatter",
                mode: "lines",
                name: m.model.version,
                x: m.rolling.map((p) => p.date),
                y: m.rolling.map((p) => p.metrics.brier),
                line: { color: i === 0 ? colors.primary : colors.secondary },
                connectgaps: false,
              },
        );
        if (kind === "calibration")
          traces.unshift({
            type: "scatter",
            mode: "lines",
            name: "Perfect calibration",
            x: [0, 1],
            y: [0, 1],
            line: { color: colors.neutral, dash: "dash" },
          });
        return P.newPlot(
          el,
          traces,
          {
            autosize: true,
            height: 300,
            paper_bgcolor: "transparent",
            plot_bgcolor: "transparent",
            font: { color: colors.text, size: 11 },
            margin: { l: 60, r: 16, t: 10, b: 65 },
            xaxis: {
              title: {
                text:
                  kind === "calibration"
                    ? "Predicted home-win probability"
                    : "Date",
              },
              gridcolor: colors.grid,
              ...(kind === "calibration"
                ? { range: [0, 1], tickformat: ".0%" }
                : {}),
            },
            yaxis: {
              title: {
                text: kind === "calibration" ? "Observed rate" : "Brier score",
              },
              gridcolor: colors.grid,
              ...(kind === "calibration"
                ? { range: [0, 1], tickformat: ".0%" }
                : { rangemode: "tozero" }),
            },
            legend: { orientation: "h", y: -0.28 },
            showlegend: true,
          },
          { responsive: true, displayModeBar: false, staticPlot: true },
        );
      })
      .catch(() => {
        if (!disposed)
          el.textContent = "Chart unavailable. See numeric results below.";
      });
    return () => {
      disposed = true;
      cleanup?.();
    };
  }, [models, kind, theme]);
  return (
    <div
      ref={ref}
      role="img"
      aria-label={
        kind === "calibration"
          ? "Home-win calibration chart"
          : "Rolling seven-day Brier score chart"
      }
    />
  );
}
