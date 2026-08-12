import { useEffect, useRef } from "react";
import { createChart, UTCTimestamp } from "lightweight-charts";
import { PortfolioValuePoint } from "../api";
import { usePrivacy } from "../privacy";

export default function PortfolioValueChart({ points }: { points: PortfolioValuePoint[] }) {
  const containerRef = useRef<HTMLDivElement>(null);
  const { hidden } = usePrivacy();

  useEffect(() => {
    // The price-scale labels spell out the portfolio value, so there's no
    // way to render this chart meaningfully with amounts hidden.
    if (!containerRef.current || points.length === 0 || hidden) return;

    const chart = createChart(containerRef.current, {
      width: containerRef.current.clientWidth,
      height: 220,
      layout: { background: { color: "transparent" }, textColor: "#cfd3dc" },
      grid: { vertLines: { color: "#262b36" }, horzLines: { color: "#262b36" } },
      timeScale: { borderColor: "#262b36" },
      rightPriceScale: { borderColor: "#262b36" },
    });

    const valueSeries = chart.addLineSeries({ color: "#4ade80", lineWidth: 2, title: "Current value" });
    valueSeries.setData(points.map((p) => ({ time: p.date as unknown as UTCTimestamp, value: p.total_current_value })));

    const investedSeries = chart.addLineSeries({ color: "#60a5fa", lineWidth: 1, title: "Invested value" });
    investedSeries.setData(
      points.map((p) => ({ time: p.date as unknown as UTCTimestamp, value: p.total_invested_value }))
    );

    chart.timeScale().fitContent();

    const handleResize = () => {
      if (containerRef.current) chart.applyOptions({ width: containerRef.current.clientWidth });
    };
    window.addEventListener("resize", handleResize);

    return () => {
      window.removeEventListener("resize", handleResize);
      chart.remove();
    };
  }, [points, hidden]);

  if (hidden) {
    return <div className="hint">Chart hidden while amounts are hidden.</div>;
  }

  if (points.length === 0) {
    return <div className="hint">Not enough history yet — this fills in as the scheduler keeps running.</div>;
  }

  return <div ref={containerRef} />;
}
