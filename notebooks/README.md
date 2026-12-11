# Notebooks

The training audit reports results for the released models, the effect of delayed review responses and the planning fallback for sellers outside the regular cohort. [Training and evaluation audit (in Arabic)](../docs/model-training-audit-ar.md)

**Start here:** [Shipping model lifecycle](delivery_delay_lifecycle.ipynb) covers source inspection through training, evaluation and export of the shipping model. It reads all nine CSV files.

[Weekly order planning](weekly_order_planning.ipynb) compares one-week forecasts for regular sellers, diagnoses errors and exports the shared ridge used in the planning workspace. Running it also rebuilds `data/weekly_planning.csv`.

[One model for all sellers](weekly_planning_all_sellers.ipynb) compares pooled Ridge with the deployed policy and reports weekly forecast errors separately for regular and other sellers.

[Customer service reviews](customer_service_reviews.ipynb) starts from orders, items and reviews, trains a delivery-time negative-review model and saves the fitted pipeline in `models/customer_service_reviews_v2.joblib`.

Earlier shipping experiments:

1. [Explore delivery delays](01_delivery_delay.ipynb)
2. [Train and test the first model](02_train_delay.ipynb)

## Historical dataset audit

Open **OLIST_EDA_VISUALIZATION.ipynb** in Jupyter, VS Code, or Google Colab. The notebook builds tables and charts and includes English explanations and source-integrity checks. GitHub contains source-only notebooks. Running the cells against the local Olist snapshot reproduces the outputs.

## Dataset audit scope

Retrospective exploratory analysis of all nine Olist CSV files. Data handling is limited to date parsing, safe relational aggregation, and explicitly reported eligibility rules for individual calculations or plots. No global cleaning, missing-value imputation, outlier-removal pipeline, encoding, scaling, training features, data splitting, model fitting, or deployment is included. The notebook does not export a cleaned dataset or modify source CSVs.

## Run locally

1. Use a Python environment with pandas, NumPy, matplotlib, seaborn, and IPython, plus a notebook interface such as Jupyter or VS Code.
2. Keep all nine original CSVs in one directory.
3. Set `DATA_DIR_OVERRIDE` in the first code cell if needed. Automatic discovery checks `data/raw/`, the parent directory's `data/raw/`, `/content/data/raw`, and `~/Downloads/archive-3`.
4. Restart the kernel and run all cells in order. Expected runtime depends on the computer; the largest file contains about one million geolocation observations.

## Run in Google Colab

1. Upload the `.ipynb` notebook to Colab.
2. Make the nine CSVs available together in a Colab folder, or mount your own Google Drive using the Colab interface.
3. Set `DATA_DIR_OVERRIDE` to that folder, for example `Path('/content/data/raw')`.
4. Run all cells. No automatic mount, download, package installation, or external API request is included.

Saved outputs can be viewed without uploading the dataset. Rerunning requires access to all nine files. Colab execution itself has not been tested; the notebook uses standard Python cells and broadly available analysis libraries without local helper-script dependencies.

## Analysis coverage

- Full schema, file hashes, missingness, duplicate patterns, keys and relationship coverage.
- Timestamp contradictions and per-analysis eligibility counts.
- Cardinality-safe order metrics and monetary reconciliation.
- Monthly/weekly trends, purchase timing and final status distributions.
- Basket value, freight shares and long-tailed distributions.
- Delivery durations, lateness definitions and fulfillment intervals.
- Review scores, answer timing, response coverage and delivery associations.
- Payment methods, installments and payment/item differences.
- Product metadata, category concentration and seller activity.
- Buyer frequency, repeat intervals and a fixed-window descriptive repeat measure.
- Customer states, delivery-rate support and approximate ZIP-coordinate plots.
- Descriptive correlations, interpretation limits and generated findings.

## Important interpretation rules

The notebook analyzes a historical snapshot. Item value is not profit, payment records have no settlement timestamps, final statuses are not a transition history, and missing delivery/review outcomes remain unknown. Category and seller order counts can overlap. Correlations are not causal evidence. Source periods and follow-up are incomplete or uncertain.

The historical audit used `~/Downloads/archive-3`. The primary workspace now holds the same nine source files in `data/raw/`. Embedded hashes identify the exact local files. Source version and license binding remain unverified; do not treat notebook availability as permission to redistribute raw data.

## Completed verification

All 31 code cells were executed sequentially with the local IPython/Python runtime, producing 26 embedded PNG figures and the displayed tables. Notebook structure, Python syntax, execution counts and image payloads were checked. No cell produced an error or warning output. Figures were visually reviewed, including monetary-axis readability. Order-level and category totals reconcile to independent source totals. All nine source hashes still match the original planning audit.
