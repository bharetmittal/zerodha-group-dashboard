import { useEffect, useRef, useState } from "react";
import { createChart, IChartApi, ISeriesApi, UTCTimestamp } from "lightweight-charts";
import { api, CandlePoint, NewsItem, RatiosResponse } from "../api";
import AiSummary from "../components/AiSummary";
import Modal from "../components/Modal";

interface Props {
  exchange: string;
  tradingsymbol: string;
  onClose: () => void;
}

function fmt(n: number | null | undefined) {
  return n == null ? "—" : n.toLocaleString("en-IN", { maximumFractionDigits: 2 });
}

export default function StockChart({ exchange, tradingsymbol, onClose }: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const [candles, setCandles] = useState<CandlePoint[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [ratios, setRatios] = useState<RatiosResponse | null>(null);
  const [news, setNews] = useState<NewsItem[]>([]);

  useEffect(() => {
    setLoaded(false);
    setRatios(null);
    setNews([]);
    api
      .chart(exchange, tradingsymbol)
      .then((data) => {
        setCandles(data);
        setLoaded(true);
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Failed to load chart");
        setLoaded(true);
      });
    api.ratios(tradingsymbol).then(setRatios).catch(() => setRatios({ available: false }));
    api.news(undefined, undefined, tradingsymbol).then(setNews).catch(() => setNews([]));
  }, [exchange, tradingsymbol]);

  useEffect(() => {
    if (!containerRef.current || candles.length === 0) return;

    const chart = createChart(containerRef.current, {
      width: containerRef.current.clientWidth,
      height: 420,
      layout: { background: { color: "transparent" }, textColor: "#cfd3dc" },
      grid: { vertLines: { color: "#262b36" }, horzLines: { color: "#262b36" } },
      timeScale: { borderColor: "#262b36" },
      rightPriceScale: { borderColor: "#262b36" },
    });
    chartRef.current = chart;

    const candleSeries: ISeriesApi<"Candlestick"> = chart.addCandlestickSeries({
      upColor: "#4ade80",
      downColor: "#f87171",
      borderVisible: false,
      wickUpColor: "#4ade80",
      wickDownColor: "#f87171",
    });
    candleSeries.setData(
      candles.map((c) => ({
        time: c.date as unknown as UTCTimestamp,
        open: c.open,
        high: c.high,
        low: c.low,
        close: c.close,
      }))
    );

    const volumeSeries: ISeriesApi<"Histogram"> = chart.addHistogramSeries({
      color: "#3b82f6",
      priceFormat: { type: "volume" },
      priceScaleId: "volume",
    });
    chart.priceScale("volume").applyOptions({ scaleMargins: { top: 0.85, bottom: 0 } });
    volumeSeries.setData(
      candles.map((c) => ({ time: c.date as unknown as UTCTimestamp, value: c.volume, color: "#3b82f680" }))
    );

    const sma50Series = chart.addLineSeries({ color: "#facc15", lineWidth: 1, title: "50 DMA" });
    sma50Series.setData(
      candles.filter((c) => c.sma50 != null).map((c) => ({ time: c.date as unknown as UTCTimestamp, value: c.sma50 as number }))
    );

    const sma200Series = chart.addLineSeries({ color: "#38bdf8", lineWidth: 1, title: "200 DMA" });
    sma200Series.setData(
      candles.filter((c) => c.sma200 != null).map((c) => ({ time: c.date as unknown as UTCTimestamp, value: c.sma200 as number }))
    );

    chart.timeScale().fitContent();

    const handleResize = () => {
      if (containerRef.current) chart.applyOptions({ width: containerRef.current.clientWidth });
    };
    window.addEventListener("resize", handleResize);

    return () => {
      window.removeEventListener("resize", handleResize);
      chart.remove();
      chartRef.current = null;
    };
  }, [candles]);

  return (
    <Modal
      title={
        <>
          {tradingsymbol} <span className="hint">{exchange}</span>
        </>
      }
      onClose={onClose}
    >
      {ratios?.available && (
        <div className="ratios-row">
          <div>
            <span className="hint">P/E</span> {fmt(ratios.pe)}
          </div>
          <div>
            <span className="hint">P/B</span> {fmt(ratios.pb)}
          </div>
          <div>
            <span className="hint">ROE</span> {ratios.roe != null ? `${fmt(ratios.roe)}%` : "—"}
          </div>
          <div>
            <span className="hint">EPS</span> {fmt(ratios.eps)}
          </div>
          <div>
            <span className="hint">OPM</span> {ratios.opm != null ? `${fmt(ratios.opm)}%` : "—"}
          </div>
          <div>
            <span className="hint">NPM</span> {ratios.npm != null ? `${fmt(ratios.npm)}%` : "—"}
          </div>
          {ratios.consolidated_pe != null && (
            <div>
              <span className="hint">Consol. P/E</span> {fmt(ratios.consolidated_pe)}
            </div>
          )}
        </div>
      )}
      {ratios && !ratios.available && (
        <p className="hint">Valuation ratios not available for {tradingsymbol} from BSE.</p>
      )}

      {error && <div className="error">{error}</div>}
      {!error && !loaded && <div>Loading chart data...</div>}
      {!error && loaded && candles.length === 0 && (
        <div className="hint">
          No historical data cached yet for {tradingsymbol}. This usually means Kite's Historical Data API isn't
          enabled on this account's Kite Connect app (it's a separate, paid add-on on developers.kite.trade) — check
          there if this persists.
        </div>
      )}
      <div ref={containerRef} />

      <h3>News</h3>
      <AiSummary fetcher={() => api.newsSummaryForSymbol(tradingsymbol)} refreshKey={tradingsymbol} />
      <div className="news-list">
        {news.map((item, i) => (
          <div className="card news-item" key={i}>
            <div className="news-item-header">
              {item.broadcast_date && (
                <span className="hint">{new Date(item.broadcast_date).toLocaleString("en-IN")}</span>
              )}
            </div>
            <div className="news-subject">{item.subject}</div>
            {item.description && <div className="news-description">{item.description}</div>}
            {item.attachment_url && (
              <a href={item.attachment_url} target="_blank" rel="noreferrer">
                View attachment
              </a>
            )}
          </div>
        ))}
        {news.length === 0 && <div className="hint">No recent announcements cached for {tradingsymbol}.</div>}
      </div>
    </Modal>
  );
}
