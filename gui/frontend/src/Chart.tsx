import { chartColors, useTheme } from "./theme";
import { useEffect, useRef } from "react";
import type { Matchup } from "./contracts";
export function EfficiencyChart({ matchup: m }: { matchup: Matchup }) {
  const { theme } = useTheme();
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const colors = chartColors(theme);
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
                m.away_form?.offensive_rating,
                m.away_form?.defensive_rating,
                m.away_form?.net_rating,
              ],
              marker: { color: colors.neutral },
              hovertemplate: "%{y:.1f}<extra>%{fullData.name}</extra>",
            },
            {
              type: "bar",
              name: m.game.home.abbreviation,
              x: ["Offensive", "Defensive", "Net"],
              y: [
                m.home_form?.offensive_rating,
                m.home_form?.defensive_rating,
                m.home_form?.net_rating,
              ],
              marker: { color: colors.primary },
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
            font: { color: colors.text, size: 11 },
            yaxis: { gridcolor: colors.grid, zerolinecolor: colors.zero },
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
  }, [m, theme]);
  return (
    <div
      ref={ref}
      aria-label="Offensive, defensive and net rating comparison chart"
      role="img"
    />
  );
}
