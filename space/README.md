---
title: DataPilot API
emoji: 📈
colorFrom: green
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
license: mit
---

# DataPilot serving API

Versioned order-time delivery predictions with per-request reasons, drift monitoring and Prometheus metrics.
Interactive docs at `/docs`. Source: https://github.com/JASHD12/datapilot

Set `PORT=7860` (Space default is provided by the Dockerfile `CMD` via the `PORT` variable).
Without a trained bundle the API trains and clearly labels a synthetic demo model.
