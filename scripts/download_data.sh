#!/usr/bin/env bash
# Downloads the two public source datasets into data/raw/ (about 8.3 GB in total). Raw data is NOT committed to git.
set -euo pipefail
cd "$(dirname "$0")/../data/raw" 2>/dev/null || { mkdir -p "$(dirname "$0")/../data/raw"; cd "$(dirname "$0")/../data/raw"; }
# A. Google Analytics 360 sample (Google Merchandise Store), Kaggle GA Customer Revenue Prediction test_v2 (7.6 GB CSV).
#    Original: https://www.kaggle.com/c/ga-customer-revenue-prediction/data (file test_v2.csv); public mirror used here:
curl -L -o ga_sessions_full.csv \
  "https://huggingface.co/datasets/megloughney/googleAnalyticsCustomerRevenuePrediction/resolve/main/eccomerce_data.csv"
# B. Criteo Attribution Modeling for Bidding Dataset (623 MB gz), CC BY-NC-SA 4.0
#    https://ailab.criteo.com/criteo-attribution-modeling-bidding-dataset/
curl -L -o criteo_attribution_dataset.tsv.gz \
  "https://huggingface.co/datasets/criteo/criteo-attribution-dataset/resolve/main/criteo_attribution_dataset.tsv.gz"
