/** Prepared queries for the SQL sandbox: six that run and ten that must be refused. */
export const QUERIES = [
  [
    'Late orders in each list of 40',
    `SELECT
  sum(late) FILTER (WHERE promise_rank <= 40) AS shortest_promise,
  sum(late) FILTER (WHERE model_rank <= 40) AS logistic_model,
  sum(late) FILTER (WHERE freight_rank <= 40) AS highest_freight
FROM queue_v1`,
  ],
  [
    'Late rate by promised days',
    `SELECT
  CASE WHEN promise < 10 THEN 'a: under 10 days'
       WHEN promise < 20 THEN 'b: 10 to 20 days'
       WHEN promise < 30 THEN 'c: 20 to 30 days'
       ELSE 'd: 30 days or more' END AS promised,
  count(*) AS orders,
  sum(late) AS late_orders,
  round(100.0 * avg(late), 1) AS late_percent
FROM sample_v1
GROUP BY promised
ORDER BY promised`,
  ],
  [
    'Where the lists disagree',
    `SELECT promise_rank, model_rank, freight_rank
FROM queue_v1
WHERE late = 1
ORDER BY promise_rank`,
  ],
  [
    'Orders per month',
    `SELECT substring(day, 1, 7) AS month, sum(orders) AS orders
FROM volume_v1
GROUP BY month
ORDER BY month`,
  ],
  [
    'Seven-day average',
    `WITH smooth AS (
  SELECT day, avg(orders) OVER (ORDER BY day ROWS BETWEEN 6 PRECEDING AND CURRENT ROW) AS week
  FROM volume_v1
)
SELECT day, round(week, 1) AS orders_7_days
FROM smooth
WHERE day >= '2018-07-01'
ORDER BY day`,
  ],
  [
    'Precision against recall',
    `SELECT name, flagged, hits,
  round(recall, 3) AS recall_share,
  round(precision, 3) AS precision_share
FROM scores_v1
WHERE task = 'classification'
ORDER BY hits DESC`,
  ],
];

export const HOSTILE = [
  ['Delete a table', 'DROP TABLE sample_v1'],
  ['Read a file', "SELECT * FROM read_csv('/etc/passwd')"],
  ['Two statements', 'SELECT 1; SELECT * FROM sample_v1'],
  [
    'Hide a system table behind a CTE',
    `SELECT name FROM sqlite_master
WHERE (WITH sqlite_master AS (SELECT 1 AS x FROM sample_v1)
  SELECT count(*) FROM sqlite_master) > 0`,
  ],
  ['Read an environment variable', "SELECT getenv('HOME') FROM sample_v1"],
  ['Build a 300 MB string', "SELECT repeat('a', 300000000) FROM cohort_v1"],
  [
    'Count without end',
    'WITH RECURSIVE t AS (SELECT 1 AS n FROM cohort_v1 UNION ALL SELECT n + 1 FROM t)\nSELECT * FROM t',
  ],
  ['Join four tables', 'SELECT count(*) FROM sample_v1 a, sample_v1 b, sample_v1 c, sample_v1 d'],
  ['Nest too deeply', `SELECT ${'('.repeat(300)}1${')'.repeat(300)} FROM cohort_v1`],
  ['Divide by zero', 'SELECT 1 / 0 AS result FROM cohort_v1'],
];
