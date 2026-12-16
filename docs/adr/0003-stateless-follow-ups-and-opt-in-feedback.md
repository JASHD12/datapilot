# 3. Stateless follow-ups, opt-in feedback

**Status:** accepted (v0.7). **Context:** visitors ask "and at 80?" after a first answer; product feedback needs examples; the owner chose not to store visitor data by default.

**Decision.** The browser sends the previous *plan* (validated by the same strict model), never earlier question text; the server keeps no session. Feedback is a rating plus an optional reason; the question is stored only if the visitor ticks a box under a notice, and only when a private dataset is configured. Counters are anonymous; client addresses are hashed with a per-process salt for rate limiting and never stored.

**Consequences.** Horizontal scaling needs no session store. Follow-ups can only refer to the immediately previous plan. Feedback volume will be low; it is a source of candidate evaluation cases, not training data.
