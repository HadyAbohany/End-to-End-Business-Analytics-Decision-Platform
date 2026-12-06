"""Export the shipping notebook's fitted sklearn pipeline as portable numeric parameters."""
import hashlib
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

FEATURES = ["promised_days", "customer_state", "item_count", "seller_count", "interstate",
            "log_distance", "log_freight", "network_late_rate", "lane_late_rate",
            "first_seller_late_rate", "lane_slack_days", "seller_slack_days", "state_missed_14d"]


def export_shipping_model(saved, data_dir, destination):
    pipeline = saved["model"]
    if saved["features"] != FEATURES or type(pipeline[-1]).__name__ != "LogisticRegression":
        raise ValueError("The shipping-v2 release expects its validated 13-feature logistic model.")
    files = [*Path(data_dir).glob("olist_*_dataset.csv"), Path(data_dir) / "product_category_name_translation.csv"]
    if len(files) != 9:
        raise ValueError("Expected the nine Olist source files.")
    inventory = "".join(f"{p.name} {hashlib.sha256(p.read_bytes()).hexdigest()}\n" for p in sorted(files))
    nums = pipeline[0].named_transformers_["numbers"]
    cats = pipeline[0].named_transformers_["names"]
    columns = list(pipeline[0].transformers_[0][2])
    weights = pipeline[-1].coef_[0]
    model = {"schema": "shipping-v2", "snapshot": hashlib.sha256(inventory.encode()).hexdigest(),
             "features": FEATURES, "numeric_features": columns, "cutoff": saved["cutoff"],
             "median": nums[0].statistics_.tolist(), "mean": nums[1].mean_.tolist(),
             "scale": nums[1].scale_.tolist(), "intercept": pipeline[-1].intercept_.item(),
             "weights": weights[:len(columns)].tolist(),
             "state_weights": dict(zip(cats[1].categories_[0], weights[len(columns):].tolist()))}
    model["version"] = "shipping-v2-" + hashlib.sha256(json.dumps(model, sort_keys=True).encode()).hexdigest()[:12]
    destination.parent.mkdir(exist_ok=True)
    with NamedTemporaryFile("w", dir=destination.parent, delete=False) as tmp:
        json.dump(model, tmp, indent=2, sort_keys=True, allow_nan=False)
        tmp.write("\n")
    Path(tmp.name).replace(destination)
    return model
