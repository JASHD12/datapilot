/** The four engineering perspectives: a finding, a decision, a limit and where to check it. */
// This case study describes the published Olist experiments, even in a local workspace.
// Source links beside each result point to the matching protocol, report and test.
export const pathsByRole = {
  ai: {
    title: 'AI engineering',
    question: 'Should a fine-tuned model choose the tools?',
    decision:
      'Route supported questions through typed rules. Use retrieval for source passages and check every proposed tool ' +
      'call before execution.',
    finding: '270 vs 185',
    unit: 'exact plans out of 300 synthetic questions',
    result:
      'Rules matched 270 expected plans. After LoRA fine-tuning on 1,500 examples, Qwen2.5-0.5B matched 185. The ' +
      'fine-tuned planner stayed out of the public route.',
    limit:
      'Synthetic questions underrepresent real phrasing. Evaluate paraphrases and unsupported questions with ' +
      'independent human labels before promotion.',
    demo: ['#evaluations', 'Compare planner and retrieval runs'],
    source: ['training/evaluate.py', 'Planner evaluation'],
    test: 'tests/test_planner_training.py',
    report: 'docs/PLANNER_MODEL.md',
  },
  ml: {
    title: 'Machine learning',
    question: 'Will the training and serving paths agree?',
    decision:
      'Train on past orders whose outcomes were known before the cutoff. Export the same four inputs, coefficients and ' +
      'scaling for the API and browser.',
    finding: '400 orders',
    unit: 'checked for prediction parity',
    result:
      'The parity test compares logistic probabilities and ridge estimates across the full 400-order sample. The ' +
      'original training split retained 75,128 orders after excluding 2,048 pending labels.',
    limit:
      'Matching two implementations cannot prove accuracy on later orders. Add a later holdout and check calibration by month.',
    demo: ['#models', 'Train and score in the browser'],
    source: ['src/datapilot/serving/bundle.py', 'Serving bundle'],
    test: 'tests/test_serving.py',
    report: 'docs/SERVING.md',
  },
  data: {
    title: 'Data science',
    question: 'Which orders should a team review first?',
    decision:
      'Compare rankings under the same review budget. Count late deliveries among the first 40 orders in each queue and ' +
      'include a random baseline.',
    finding: '6 vs 1',
    unit: 'late deliveries found in 40 reviews',
    result:
      'The shortest promised delivery window found six of the eleven late orders. Logistic regression found one. Random ' +
      'selection would find 1.1 on average.',
    limit:
      'A sample of 400 orders is small. Repeat on later periods and measure whether staff intervention changes outcomes.',
    demo: ['#analyst?k=40', 'Change the review budget'],
    source: ['src/datapilot/analyst/tools.py', 'Queue calculation'],
    test: 'tests/test_readme_numbers.py',
    report: 'docs/ANALYST.md',
  },
  software: {
    title: 'Software engineering',
    question: 'How does the service bound a request?',
    decision:
      'Accept a typed FastAPI request, bind parameters to fixed SQL and check exceptional model proposals with the SQL ' +
      'guard. CI exercises these boundaries before deployment.',
    finding: '783 ms',
    unit: '95th percentile latency with one client',
    result:
      'The warm HTTPS benchmark recorded no errors across 200 paced requests. Five prompts were tested with one and two ' +
      'clients. Latency includes network time.',
    limit:
      'This workload cannot establish sustained capacity or cold-start performance. Test mixed traffic and recovery under load separately.',
    demo: ['#status', 'Inspect service health'],
    source: ['src/datapilot/agent/sql_guard.py', 'SQL guard'],
    test: 'tests/test_sql_guard.py',
    report: 'docs/benchmarks/analyst-hosted.json',
  },
};
