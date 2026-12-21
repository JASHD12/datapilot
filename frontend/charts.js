/** Charts and result tables. Labels stay in HTML, so resizing never shrinks them. */
import {results, source, state} from './state.js?v=0.10.0-5c61732c';
import {empty, esc, number, percent, table} from './ui.js?v=0.10.0-5c61732c';

function chartTable(rows, title, sourceLabel) {
  return `<details class="chart-values"><summary>View data table · ${number(rows.length)} rows</summary>
    <p>${esc(title)} · ${esc(sourceLabel)}</p>${table(rows, null, rows.length)}</details>`;
}

export function bars(rows, label = 'category', value = 'count', unit = 'orders') {
  if (!rows?.length) return empty('No distribution available', 'This dataset does not contain the selected fields.');
  const shown = rows.slice(0, 8);
  const max = Math.max(Number.EPSILON, ...shown.map(row => Number(row[value]) || 0));
  const display = row => String(row[label]).replaceAll('_', ' ');
  const sourceLabel = state.route === 'reviews' ? 'Review experiment' : source().label;
  const units =
    value === 'importance' ? 'relative importance' : source().kind !== 'public' && unit === 'orders' ? 'records' : unit;
  return `<div class="bars">${shown
    .map(
      row =>
        `<div class="bar-row"><div class="bar-row-head"><span>${esc(display(row))}</span><strong>${number(
          row[value],
          value === 'importance' ? 3 : 0,
        )}</strong></div><div class="bar-track"><div class="bar-fill" style="width:${Math.max(
          0,
          (Number(row[value]) / max) * 100,
        )}%"></div></div></div>`,
    )
    .join('')}</div>
    <p class="chart-source">${esc(units)} · ${esc(sourceLabel)}</p>
    ${chartTable(
      shown.map(row => ({[label]: display(row), [units]: row[value]})),
      units,
      sourceLabel,
    )}`;
}

// Keep the text in HTML so resizing the plot never shrinks the labels.
let chartId = 0;

export function lineChart(rows, series = [{key: 'count', label: 'Observed', color: 'var(--blue)'}], height = 228) {
  if (!rows?.length)
    return empty('No time series available', 'Provide a complete date column to explore changes over time.');
  const present = value => value != null && Number.isFinite(Number(value));
  const points = rows.filter(row => series.some(line => present(row[line.key])));
  if (!points.length) return empty('No numeric values', 'The series does not have numeric chart values.');
  const values = points
    .flatMap(row => series.map(line => row[line.key]))
    .filter(present)
    .map(Number);
  const min = Math.min(0, ...values),
    max = Math.max(1, ...values);
  const range = max - min;
  const x = index => (points.length === 1 ? 50 : (100 * index) / (points.length - 1)).toFixed(3);
  const y = value => (100 - ((value - min) * 100) / range).toFixed(3);
  const grid = Array.from({length: 5}, (_, i) => {
    const value = min + (range * i) / 4;
    return `<div class="grid-line" style="top:${y(value)}%"><span>${number(value, range < 10 ? 2 : 0)}</span></div>`;
  }).join('');
  const fillId = `area-${++chartId}`;
  const lines = series
    .map(line => {
      let active = false;
      const d = points
        .map((row, i) => {
          if (!present(row[line.key])) {
            active = false;
            return '';
          }
          const command = active ? 'L' : 'M';
          active = true;
          return `${command}${x(i)},${y(row[line.key])}`;
        })
        .join(' ');
      const area =
        series.length === 1 && points.length > 1 ? `<path d="${d} L100,100 H0 Z" fill="url(#${fillId})"/>` : '';
      return `${area}<path d="${d}" fill="none" stroke="${line.color}" stroke-width="${line.width || 2.4}"
        vector-effect="non-scaling-stroke" ${
          line.dashed ? 'stroke-dasharray="6 5"' : ''
        } stroke-linejoin="round" stroke-linecap="round"/>`;
    })
    .join('');
  const ticks = [...new Set([0, Math.floor((points.length - 1) / 2), points.length - 1])];
  const date = i => String(points[i].date ?? i).slice(0, 10);
  const units = source().kind === 'public' ? 'Orders per day' : 'Records per day';
  const sourceLabel =
    state.route === 'forecast' ? results().forecast.data_provenance?.label || source().label : source().label;
  const description = `${units} · ${series.map(line => line.label).join(', ')} from ${date(0)} to ${date(points.length - 1)}`;
  return `<div class="chart-container">
    <div class="chart-plot" role="img" aria-label="${esc(description)}" style="height:${height}px">
      ${grid}<svg class="chart-svg" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
        <defs><linearGradient id="${fillId}" x2="0" y2="1"><stop stop-color="var(--blue)" stop-opacity=".19"/><stop
          offset="1" stop-color="var(--blue)" stop-opacity=".01"/></linearGradient></defs>
        ${lines}
      </svg>
      <div class="chart-dates">${ticks.map(i => `<span>${esc(date(i))}</span>`).join('')}</div>
    </div>
    <div class="chart-caption">${series
      .map(
        line =>
          `<span class="legend-item"><span class="legend-line${line.dashed ? ' dashed' : ''}"
            style="color:${line.color}"></span>${esc(line.label)}</span>`,
      )
      .join('')}</div>
    <p class="chart-source">${esc(units)} · ${esc(sourceLabel)}</p>
    ${chartTable(
      points.map((row, i) =>
        Object.fromEntries([['date', date(i)], ...series.map(line => [line.label, row[line.key]])]),
      ),
      units,
      sourceLabel,
    )}
  </div>`;
}

export function modelTable(result) {
  const models = result?.models || [];
  if (!models.length)
    return empty(
      'No experiment recorded yet',
      state.replay
        ? 'This saved demonstration does not include this experiment.'
        : 'Run an experiment to compare fixed models against a simple baseline.',
    );
  const metrics = [...new Set(models.flatMap(model => Object.keys(model.metrics || {})))];
  return table(
    models.map(model =>
      Object.fromEntries([
        ['model', model.name],
        ...metrics.map(key => [key, model.metrics[key] == null ? '—' : number(model.metrics[key], 4)]),
      ]),
    ),
    ['model', ...metrics],
  );
}

export function benchmarkFinding(task) {
  if (source().kind !== 'public') return '';
  const records = results()[task]?.models || [];
  const logistic = records.find(item => item.name === 'Logistic regression')?.metrics;
  if (task === 'classification' && logistic) {
    return `<p class="finding"><strong>${percent(logistic.recall)} recall · ${percent(logistic.precision)} precision</strong>
      Logistic regression flags most late orders, but most alerts are false alarms. <a href="#analyst?k=40">Test a fixed
        review budget →</a></p>`;
  }
  const best = records
    .filter(row => Number.isFinite(row.metrics?.mae))
    .sort((a, b) => a.metrics.mae - b.metrics.mae)[0];
  if (!best) return '';
  const unit = task === 'forecast' ? 'orders per day' : 'days';
  return `<p class="finding"><strong>${number(best.metrics.mae, 2)} ${unit} · lowest mean absolute error</strong>
    ${esc(best.name)} had the smallest average miss on this holdout. ${
      task === 'forecast'
        ? 'This measures one-day forecasts only.'
        : 'A lower error means a closer estimate of delivery duration.'
    }</p>`;
}

export function studyConfusion(matrix, labels) {
  if (!Array.isArray(matrix) || !matrix.length)
    return empty('No confusion matrix', 'This evaluation has no confusion counts.');
  const max = Math.max(1, ...matrix.flat().map(Number).filter(Number.isFinite));
  return `<div class="table-wrap" tabindex="0" role="region" aria-label="Confusion matrix"><table
    class="data-table confusion-table"><caption>Rows show actual ratings and columns show predictions. Darker cells indicate
  more reviews.</caption><thead><tr><th scope="col">Actual / predicted</th>${labels
    .map(label => `<th scope="col">${esc(label)}</th>`)
    .join('')}</tr></thead><tbody>${matrix
    .map(
      (row, i) =>
        `<tr><th scope="row">${esc(labels[i])}</th>${row
          .map(
            value =>
              `<td style="--cell-shade:${Math.min(1, Math.max(0, Number(value) / max)).toFixed(3)}">${number(value)}</td>`,
          )
          .join('')}</tr>`,
    )
    .join('')}</tbody></table></div>`;
}
