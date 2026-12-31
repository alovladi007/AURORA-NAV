"""Adapters for the three legacy TensorFlow exercises and private model bundles."""

import io
import json
import math
import re
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
from zipfile import ZipFile

from app.core.storage import get_storage_service
from app.ml import UnderwaterChannelPredictor, generate_synthetic_channel_data
from app.ml.anomaly_detection import SensorAnomalyDetector, generate_synthetic_sensor_data
from app.ml.ins_error_correction import (
    INSErrorCorrectionModel,
    generate_synthetic_ins_training_data,
)

MODEL_TYPES = {"channel_predictor", "ins_correction", "anomaly_detector"}


class SensorAutoencoder(SensorAnomalyDetector):
    """Build the legacy network with explicit encoder and decoder submodels.

    The old helper sliced at a dropout layer, leaving the first decoder dense
    layer out. Its next dense layer expected 32 features but received 16.
    """

    def _build_model(self):
        from tensorflow import keras

        def hidden(width: int):
            return [
                keras.layers.Dense(width, activation="relu"),
                keras.layers.BatchNormalization(),
                keras.layers.Dropout(0.2),
            ]

        self.encoder = keras.Sequential(
            [
                keras.Input(shape=(self.input_dim,)),
                *hidden(64),
                *hidden(32),
                keras.layers.Dense(self.latent_dim, activation="relu", name="latent"),
            ],
            name="encoder",
        )
        self.decoder = keras.Sequential(
            [
                keras.Input(shape=(self.latent_dim,)),
                *hidden(32),
                *hidden(64),
                keras.layers.Dense(self.input_dim, name="reconstruction"),
            ],
            name="decoder",
        )
        self.model = keras.Sequential([self.encoder, self.decoder])
        self.model.compile(
            optimizer=keras.optimizers.Adam(learning_rate=self.learning_rate),
            loss="mse",
            metrics=["mae"],
        )


def new_training_id(user_id: int, org_id: int) -> str:
    return f"train-{user_id}-{org_id}-{uuid4().hex}"


def training_org(training_id: str, user_id: int) -> int:
    """Validate both the task family and the owner before any result lookup."""
    match = re.fullmatch(rf"train-{user_id}-(0|[1-9][0-9]{{0,9}})-[a-f0-9]{{32}}", training_id)
    if not match:
        raise ValueError("Unknown training job")
    return int(match[1])


def bundle_key(training_id: str, user_id: int) -> str:
    org_id = training_org(training_id, user_id)
    return f"models/{org_id}/{user_id}/{training_id}.zip"


def _prepare(model_type: str, config: dict):
    count = config["num_samples"]
    if model_type == "channel_predictor":
        params = {
            "sequence_length": config.get("sequence_length", 10),
            "prediction_horizon": config.get("prediction_horizon", 5),
        }
        model = UnderwaterChannelPredictor(**params)
        return model, generate_synthetic_channel_data(num_samples=count, **params)
    if model_type == "ins_correction":
        length = config.get("sequence_length", 100)
        model = INSErrorCorrectionModel(sequence_length=length)
        # Keras 3 requires metrics for each named output of this multi-head model.
        model.model.compile(
            optimizer=model.model.optimizer,
            loss=model.model.loss,
            loss_weights={"position_error": 1.0, "velocity_error": 0.5, "attitude_error": 0.5},
            metrics={name: ["mae"] for name in model.model.output_names},
        )
        samples = generate_synthetic_ins_training_data(num_samples=count, sequence_length=length)
        return model, (samples,)
    if model_type == "anomaly_detector":
        model = SensorAutoencoder(latent_dim=16)
        readings, _ = generate_synthetic_sensor_data(num_normal=count, num_anomalous=0)
        return model, (readings,)
    raise ValueError("Unknown training model")


def _summarize(history: dict, model) -> dict:
    summary = {"epochs_trained": len(history["loss"])}
    for source in (
        "loss",
        "val_loss",
        "val_mae",
        "val_position_error_loss",
        "val_velocity_error_loss",
        "val_attitude_error_loss",
    ):
        if source in history:
            name = source.replace("_error_loss", "_loss")
            summary[f"final_{name}"] = float(history[source][-1])
    if getattr(model, "threshold", None) is not None:
        summary["threshold"] = float(model.threshold)
    if not all(math.isfinite(value) for value in summary.values()):
        raise ValueError("Non-finite training metrics")
    return summary


def train_and_store(
    model_type: str,
    config: dict,
    user_id: int,
    org_id: int,
    training_id: str,
    progress: Callable[[str], None] | None = None,
) -> dict:
    """Train on synthetic examples. Keep weights isolated from shared inference."""
    if training_org(training_id, user_id) != org_id:
        raise ValueError("Training job organization mismatch")
    if progress:
        progress("generating_data")
    model, args = _prepare(model_type, config)
    if progress:
        progress("training")
    history = model.train(
        *args, validation_split=0.2, epochs=config["epochs"], batch_size=config["batch_size"]
    )
    result = {
        "status": "completed",
        "training_id": training_id,
        "model_type": model_type,
        "dataset": "synthetic",
        "training_history": _summarize(history, model),
    }
    if progress:
        progress("saving")
    data = io.BytesIO()
    with TemporaryDirectory() as directory, ZipFile(data, "w") as bundle:
        root = Path(directory)
        model.save(str(root / f"{model_type}.keras"))
        for path in sorted(root.iterdir()):
            bundle.write(path, path.name)
        manifest = {**result, "training_config": config, "validation_split": 0.2}
        bundle.writestr("manifest.json", json.dumps(manifest, indent=2, allow_nan=False))
    get_storage_service().backend.upload(
        bundle_key(training_id, user_id), data.getvalue(), "application/zip"
    )
    return result
