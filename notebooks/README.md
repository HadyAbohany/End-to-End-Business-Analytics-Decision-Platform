# Notebooks

| Notebook | Purpose |
|---|---|
| [Weekly order planning](weekly_order_planning.ipynb) | Compare weekly forecasts, inspect misses and export the ridge model used by the planning workspace. |
| [Shipping model lifecycle](delivery_delay_lifecycle.ipynb) | Inspect the nine source files, build historical features, train, evaluate and export the shipping model used by the API. |
| [Delivery delay EDA](01_delivery_delay.ipynb) | Examine source tables, missing values and checkout features. |
| [Train the delay model](02_train_delay.ipynb) | Build time splits, compare on validation, freeze a model and score the test period. |
| [Original dataset exploration](OLIST_EDA_VISUALIZATION.ipynb) | Explore the broader Olist dataset and its relational checks. |

The earlier delay EDA and baseline training notebooks read the local PostgreSQL database. See the [setup instructions](../README.md).
