---
title: DataPilot Operations Analyst
emoji: 📈
colorFrom: green
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
license: mit
---

# DataPilot Operations Analyst

Ask which historical orders to review under a fixed capacity, inspect the cited evidence and compare the results with a simple rule. This public demonstration uses a fixed Olist dataset. Keep personal or confidential information out of requests.

[Source and setup](https://github.com/JASHD12/datapilot) · [Data attribution](frontend/DATA_LICENSE.txt) · [Release manifest](release-manifest.json)

The API provides interactive documentation at `/docs`, release readiness at `/ready`, runtime information at `/v1/analyst/version`, and recorded automatic checks at `/v1/evaluations/latest`. Public serving has no workbench upload or training routes. Batch prediction accepts only the delivery input schema. The reference models describe historical delivered orders. Scores are uncalibrated. No customer savings or current Olist integration are claimed.

The application code is MIT licensed. Olist-derived artifacts retain CC BY-NC-SA 4.0 attribution and terms. Pretrained model weights retain their publishers' licenses.
