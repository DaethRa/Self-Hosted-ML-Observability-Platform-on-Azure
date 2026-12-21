import os
import json
import joblib
import pandas as pd
import mlflow
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field, root_validator
from typing import List, Optional
from datetime import datetime
import uvicorn
from src.monitoring import extract_features_from_enriched, log_prediction

from prometheus_fastapi_instrumentator import Instrumentator
from prometheus_client import Histogram, Gauge

from mlflow.tracking import MlflowClient
from pathlib import Path
import tempfile

import sys
from src import custom_transformers
sys.modules['custom_transformers'] = custom_transformers

MLFLOW_TRACKING_URI = os.getenv("MLFLOW_TRACKING_URI", "sqlite:///mlflow.db")
MODEL_NAME = "olist_model"
ALIAS = "champion"
LOCAL_CACHE_PATH = "models/champion_model_cache.joblib"
MODEL_DIR = os.getenv("MODEL_DIR", "models")

mlflow.set_tracking_uri(MLFLOW_TRACKING_URI)

CACHE_BUNDLE_PATH = Path(
    "/app/monitoring/model_cache/bundle.joblib"
)

try:
    with open(os.path.join(MODEL_DIR, "metadata.json")) as f:
        metadata = json.load(f)
except FileNotFoundError:
    metadata = {}

LEGACY_THRESHOLD = float(
    metadata.get("optimal_threshold", 0.5)
)


def save_cache(bundle):
    CACHE_BUNDLE_PATH.parent.mkdir(
        parents=True, exist_ok=True
    )

    fd, temp_path = tempfile.mkstemp(
        dir=CACHE_BUNDLE_PATH.parent
    )
    os.close(fd)

    try:
        joblib.dump(bundle, temp_path)
        os.replace(temp_path, CACHE_BUNDLE_PATH)
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)


def load_model():
    try:
        client = MlflowClient()

        version = client.get_model_version_by_alias(
            MODEL_NAME, ALIAS
        )

        model_version = str(version.version)

        threshold = version.tags.get("optimal_threshold")
        threshold_source = "registry"

        if threshold is None and version.run_id:
            run = client.get_run(version.run_id)
            threshold = run.data.params.get("optimal_threshold")

        if threshold is None:
            if model_version != "1":
                raise ValueError("Model threshold is missing")

            threshold = LEGACY_THRESHOLD
            threshold_source = "legacy_metadata"

        threshold = float(threshold)

        if not 0 <= threshold <= 1:
            raise ValueError("Invalid model threshold")

        model_uri = f"models:/{MODEL_NAME}/{model_version}"

        loaded_model = mlflow.sklearn.load_model(model_uri)

        bundle = {
            "pipeline": loaded_model,
            "version": model_version,
            "threshold": threshold,
            "threshold_source": threshold_source,
        }

        # Cache failure must not prevent inference
        try:
            save_cache(bundle)
            print("Model cache updated successfully")
        except Exception as error:
            print("Cache update failed:", type(error).__name__)

        print(f"Model Version {model_version} loaded from MLflow")

        return bundle, "mlflow"

    except Exception as error:
        print("MLflow loading failed:", type(error).__name__)

        if CACHE_BUNDLE_PATH.exists():
            try:
                bundle = joblib.load(CACHE_BUNDLE_PATH)
                print("Model loaded from persistent cache")
                return bundle, "cache"
            except Exception as cache_error:
                print("Cache loading failed:", type(cache_error).__name__)

        if os.path.exists(LOCAL_CACHE_PATH):
            try:
                return {
                    "pipeline": joblib.load(LOCAL_CACHE_PATH),
                    "version": "bundled-unknown",
                    "threshold": LEGACY_THRESHOLD,
                    "threshold_source": "legacy_metadata",
                }, "bundled_cache"
            except Exception as cache_error:
                print("Bundled cache failed:", type(cache_error).__name__)

        return None, "unavailable"


model_bundle, MODEL_SOURCE = load_model()

pipeline = (
    model_bundle["pipeline"]
    if model_bundle else None
)

MODEL_VERSION = (
    model_bundle["version"]
    if model_bundle else "unknown"
)

OPTIMAL_THRESHOLD = (
    model_bundle["threshold"]
    if model_bundle else LEGACY_THRESHOLD
)

THRESHOLD_SOURCE = (
    model_bundle["threshold_source"]
    if model_bundle else "unavailable"
)

app = FastAPI(title="Olist Review Predictor", version=metadata.get("git_sha", "unknown")[:7])

instrumentator = Instrumentator().instrument(app).expose(app, endpoint="/metrics")

MODEL_INFO = Gauge(
    "ml_model_info",
    "Currently served model information",
    ["model_version", "model_source"]
)

MODEL_INFO.labels(
    model_version=MODEL_VERSION,
    model_source=MODEL_SOURCE
).set(1)

PREDICTION_PROBABILITY = Histogram(
    "model_prediction_probability",
    "Distribution of prediction probabilities",
    buckets=(0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0)
)

class OrderItem(BaseModel):
    order_item_id: int
    product_id: str
    seller_id: str
    price: float
    freight_value: float

class OrderPayload(BaseModel):
    order_id: str
    customer_id: str
    customer_unique_id: str
    customer_zip_code_prefix: int
    customer_state: str
    order_purchase_timestamp: datetime
    order_approved_at: Optional[datetime] = None
    order_estimated_delivery_date: datetime
    order_delivered_customer_date: datetime
    payment_count: int
    total_payment: float
    max_installments: int
    items_data: List[OrderItem] = Field(..., min_items=1)

    @root_validator(pre=True)
    def check_delivered(cls, values):
        if not values.get('order_delivered_customer_date'):
            raise ValueError("Predictions require delivered orders.")
        return values

def predict(df: pd.DataFrame) -> tuple[dict, pd.DataFrame]:
    # 1. Generate features once
    enriched = pipeline.named_steps["enricher"].transform(df)

    # 2. Predict using the remaining fitted pipeline
    probability = float(
        pipeline.named_steps["tail"].predict_proba(enriched)[0, 1]
    )

    is_bad = bool(probability >= OPTIMAL_THRESHOLD)

    PREDICTION_PROBABILITY.observe(probability)

    result = {
        "probability": probability,
        "is_bad_review": is_bad,
        "threshold": OPTIMAL_THRESHOLD,
        "model_version": MODEL_VERSION,
    }

    return result, enriched

@app.post("/predict")
def predict_endpoint(payload: OrderPayload):
    if pipeline is None:
        raise HTTPException(
            status_code=503, 
            detail="Model is not loaded yet. Train and register a model in MLflow first."
        )

    try:
        data_dict = payload.model_dump() if hasattr(payload, 'model_dump') else payload.dict()
        df = pd.DataFrame([data_dict])
        
        date_cols = ['order_purchase_timestamp', 'order_approved_at', 
                     'order_estimated_delivery_date', 'order_delivered_customer_date']
        for col in date_cols:
            if col in df.columns:
                df[col] = pd.to_datetime(df[col])
                
        result, enriched = predict(df)

        try:
            features = extract_features_from_enriched(enriched)

            log_prediction(
                order_id=payload.order_id,
                features=features,
                result=result,
            )
        except Exception as log_error:
            print(f"Monitoring logging failed: {log_error}")

        return {
            "order_id": payload.order_id,
            "prediction": result
        }
    except ValueError as ve:
        raise HTTPException(status_code=422, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/health")
def health():
    if pipeline is None:
        raise HTTPException(
            status_code=503,
            detail="Model is not loaded"
        )

    return {
        "status": "ok",
        "model_loaded": True,
        "model_version": MODEL_VERSION,
        "model_source": MODEL_SOURCE,
        "threshold": OPTIMAL_THRESHOLD,
        "threshold_source": THRESHOLD_SOURCE,
    }

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)