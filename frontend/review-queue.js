/** Compute the standardized linear score used by the order form and queue. */
export function linearPredict(model, values) {
  const coefficients = Array.isArray(model.coefficients?.[0]) ? model.coefficients[0] : model.coefficients;
  const intercept = Array.isArray(model.intercept) ? model.intercept[0] : model.intercept;
  let result = Number(intercept);
  model.features.forEach((name, i) => {
    const raw = values[name];
    const value = raw === null || raw === undefined || raw === '' ? NaN : Number(raw);
    const input = Number.isFinite(value) ? value : model.impute[i];
    result += (coefficients[i] * (input - model.mean[i])) / model.scale[i];
  });
  if (!Number.isFinite(result)) throw new Error('The model artifact could not produce a finite result.');
  return result;
}

/** Rank on purchase-time data. Only then consult outcomes to count hits at each k. */
export function reviewQueue(snapshot, sample) {
  const model = snapshot.browser_models.classification;
  const task = sample.tasks.classification;
  const {x, y} = task.test;
  if (
    model.model !== 'logistic' ||
    model.cutoff !== sample.source.cutoff ||
    model.target !== 'delivery_late' ||
    task.target !== model.target ||
    !['promised_days', 'freight_value', ...model.features].every(key => task.features.includes(key)) ||
    !x.length ||
    x.length !== y.length ||
    !y.every(label => label === 0 || label === 1)
  ) {
    throw new Error('Incompatible order sample and classifier.');
  }
  const scores = x.map((row, index) => {
    if (row.length !== task.features.length || !row.every(Number.isFinite)) {
      throw new Error('Invalid inputs in the order sample.');
    }
    const values = Object.fromEntries(task.features.map((key, i) => [key, row[i]]));
    // The sigmoid is monotone. Sorting logits also avoids rounding ties at 0 or 1.
    return {index, model: linearPredict(model, values), promise: -values.promised_days, freight: values.freight_value};
  });
  const capacity = scores.length;
  const late = y.reduce((sum, label) => sum + label, 0);
  const cumulative = {};
  /** The place of each late order in each list, counted from 1. */
  const places = {};
  for (const key of ['promise', 'model', 'freight']) {
    const ranked = [...scores].sort((a, b) => b[key] - a[key] || a.index - b.index);
    const hits = [0];
    for (const {index} of ranked) hits.push(hits.at(-1) + y[index]);
    cumulative[key] = hits;
    places[key] = new Map();
    ranked.forEach(({index}, i) => y[index] && places[key].set(index, i + 1));
  }
  return {
    capacity,
    late,
    /** Late orders that two lists of k orders find alone and together. */
    pair(k, a, b) {
      const counts = {onlyA: 0, onlyB: 0, both: 0};
      for (const [index, place] of places[a]) {
        const inA = place <= k;
        const inB = places[b].get(index) <= k;
        if (inA && inB) counts.both += 1;
        else if (inA) counts.onlyA += 1;
        else if (inB) counts.onlyB += 1;
      }
      return {...counts, p: pairedTest(counts.onlyA, counts.onlyB)};
    },
    holdout: model.test_rows,
    cutoff: model.cutoff,
    train: model.train_rows,
    at(k) {
      if (!Number.isInteger(k) || k < 0 || k > capacity) throw new RangeError('Invalid review capacity.');
      const summarize = hits => ({
        hits,
        missed: late - hits,
        onTime: k - hits,
        recall: late ? hits / late : null,
        precision: k ? hits / k : null,
      });
      return {
        model: summarize(cumulative.model[k]),
        promise: summarize(cumulative.promise[k]),
        freight: summarize(cumulative.freight[k]),
        random: summarize((late * k) / capacity),
      };
    },
  };
}

const choose = (n, r) => {
  let result = 1;
  for (let i = 1; i <= r; i++) result *= (n - r + i) / i;
  return r > n ? 0 : result;
};

/** What a random list of k orders finds: the exact hypergeometric chance of 0, 1, … late orders. */
export function randomChances(capacity, late, k) {
  return Array.from(
    {length: late + 1},
    (_, hits) => (choose(k, hits) * choose(capacity - k, late - hits)) / choose(capacity, late),
  );
}

/** The central 95% range of a random list: at most 2.5% of the draws lie on either side. */
export function randomBand(chances) {
  const tail = list => {
    let sum = 0;
    return list.findIndex(chance => (sum += chance) > 0.025);
  };
  return {low: tail(chances), high: chances.length - 1 - tail([...chances].reverse())};
}

/** The chance that a random list finds at least this many. */
export const chanceAtLeast = (chances, hits) =>
  Math.min(
    1,
    chances.slice(hits).reduce((sum, chance) => sum + chance, 0),
  );

/** Exact two-sided paired test on the late orders that only one of two lists finds. */
export function pairedTest(onlyA, onlyB) {
  const n = onlyA + onlyB;
  let tail = 0;
  for (let i = 0; i <= Math.min(onlyA, onlyB); i++) tail += choose(n, i);
  return Math.min(1, (2 * tail) / 2 ** n);
}
