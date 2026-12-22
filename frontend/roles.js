/**
 * The four engineering perspectives: a finding, a decision, a limit and where to check it.
 * `front` is the short version. scripts/build_front_page.py writes it into index.html, so run that after a change.
 */
// This case study describes the published Olist experiments, even in a local workspace.
// Source links beside each result point to the matching protocol, report and test.
export const pathsByRole = {
  ai: {
    title: 'AI engineering',
    front: {
      name: 'AI',
      action: 'try to break it',
      demo: {
        text: 'Send eight hostile requests',
        note: 'See where each one stops, and which one still gets through.',
        run: 'break',
      },
      read: [
        ['src/datapilot/analyst/engine.py', 'Engine and its checks'],
        ['tests/test_sql_guard.py', 'SQL guard tests'],
      ],
      ask: [
        'Why did the fine-tuned planner lose, and what would make you ship it?',
        'Which bad requests still get an answer, and how would you find more of them?',
      ],
    },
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
    front: {
      name: 'ML',
      question: 'Does the trained model beat a simple sort?',
      action: 'compare the rankings',
      demo: {
        text: 'Review 80 orders',
        note: 'Compare the model with simple rankings and with chance at the same budget.',
        run: 'rankings',
      },
      read: [
        ['src/datapilot/features.py', 'Point-in-time features'],
        ['tests/test_features.py', 'Feature tests'],
      ],
      check: ['587 of 674', 'late holdout orders found, at 4.99% precision', 'docs/ANALYST.md'],
      ask: [
        'The model finds 87% of late orders and is right 5% of the time. Who could use that?',
        'How do you know that a feature uses nothing from after the prediction time?',
      ],
    },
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
    front: {
      name: 'Data',
      action: 'query the tables',
      demo: {
        text: 'Run a query',
        note: 'Count the late orders in each list yourself, then write your own SQL.',
        run: 'tables',
      },
      read: [
        ['docs/EXPERIMENT_DESIGN.md', 'Experiment design'],
        ['scripts/power_analysis.py', 'Power analysis'],
      ],
      ask: [
        'What can 11 late orders settle, and what would you run next?',
        'How many orders would a real experiment need, and why?',
      ],
    },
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
    front: {
      name: 'Software',
      action: 'call the API',
      demo: {
        text: 'Call a tool over MCP',
        note: 'See the messages, then copy the server address or a curl, Python or JavaScript call.',
        run: 'connect',
      },
      read: [
        ['src/datapilot/analyst/api.py', 'API and admission queue'],
        ['tests/test_analyst.py', 'API and privacy tests'],
      ],
      ask: [
        'What does the seventh simultaneous request get, and why?',
        'What happens to a question sent while the API is asleep?',
      ],
    },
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
      'This run says nothing about many users at once. In a separate test on a GitHub runner with 2 CPUs, the container gave ' +
      '7.81 answers a second to one client and 7.26 to sixteen. The public Space was not load-tested.',
    demo: ['#status', 'Inspect service health'],
    source: ['src/datapilot/agent/sql_guard.py', 'SQL guard'],
    test: 'tests/test_sql_guard.py',
    report: 'docs/benchmarks/analyst-hosted.json',
  },
};
