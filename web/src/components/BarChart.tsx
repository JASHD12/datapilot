import type { Metric } from '../content'

/** Accessible horizontal bar chart in plain SVG/HTML; values start at zero. */
export default function BarChart({ metrics, title, unit }: { metrics: Metric[]; title: string; unit: string }) {
  const max = Math.max(...metrics.map((m) => m.value))
  return (
    <figure className="chart" role="group" aria-label={title}>
      <figcaption>{title}</figcaption>
      <ul>
        {metrics.map((m) => (
          <li key={m.label}>
            <span className="chart-label">{m.label}</span>
            <span className="chart-track" aria-hidden="true">
              <span className={m.highlight ? 'chart-bar hi' : 'chart-bar'} style={{ width: `${(m.value / max) * 100}%` }} />
            </span>
            <span className="chart-value">
              {m.display} <small>{unit}</small>
            </span>
          </li>
        ))}
      </ul>
    </figure>
  )
}
