import { useEffect, useRef } from "react";
import type { Matchup } from "./contracts";
export function EfficiencyChart({ matchup: m }: { matchup: Matchup }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    let disposed = false;
    let cleanup: (() => void) | undefined;
    void import("plotly.js-basic-dist-min")
      .then(({ default: P }) => {
        if (disposed) return;
        cleanup = () => P.purge(el);
        return P.newPlot(
          el,
          [
            {
              type: "bar",
              name: m.game.away.abbreviation,
              x: ["Offensive", "Defensive", "Net"],
              y: [
                m.away_form.offensive_rating,
                m.away_form.defensive_rating,
                m.away_form.net_rating,
              ],
              marker: { color: "#8395ad" },
              hovertemplate: "%{y:.1f}<extra>%{fullData.name}</extra>",
            },
            {
              type: "bar",
              name: m.game.home.abbreviation,
              x: ["Offensive", "Defensive", "Net"],
              y: [
                m.home_form.offensive_rating,
                m.home_form.defensive_rating,
                m.home_form.net_rating,
              ],
              marker: { color: "#3da8f5" },
              hovertemplate: "%{y:.1f}<extra>%{fullData.name}</extra>",
            },
          ],
          {
            autosize: true,
            height: 260,
            barmode: "group",
            margin: { l: 40, r: 10, t: 8, b: 35 },
            paper_bgcolor: "transparent",
            plot_bgcolor: "transparent",
            font: { color: "#96a9c0", size: 11 },
            yaxis: { gridcolor: "#253548", zerolinecolor: "#4b617a" },
            legend: { orientation: "h", y: 1.08 },
            showlegend: true,
          },
          { responsive: true, displayModeBar: false, staticPlot: true },
        );
      })
      .catch(() => {
        if (!disposed)
          el.textContent =
            "Chart unavailable. Exact values remain in the comparison table.";
      });
    return () => {
      disposed = true;
      cleanup?.();
    };
  }, [m]);
  return (
    <div
      ref={ref}
      aria-label="Offensive, defensive and net rating comparison chart"
      role="img"
    />
  );
}
