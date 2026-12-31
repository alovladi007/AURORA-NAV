"""
ML Models API Endpoints

Provides REST API for ML-enhanced navigation and communications:
- Channel prediction
- INS error correction
- Anomaly detection
- Model training and evaluation
"""

from typing import Annotated, Dict, List, Literal, Optional, Self

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Response, status
from kombu.exceptions import OperationalError
from pydantic import BaseModel, Field, FiniteFloat, model_validator
from redis.exceptions import RedisError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.permissions import require_org_engineer
from app.core.security import get_current_user, get_optional_user
from app.core.storage import get_storage_service
from app.db.session import get_db
from app.ml import TF_AVAILABLE, UnderwaterChannelPredictor
from app.ml.anomaly_detection import SensorReading
from app.ml.ins_error_correction import INSErrorCorrectionModel
from app.ml.training import (
    MODEL_TYPES,
    SensorAutoencoder,
    bundle_key,
    new_training_id,
    train_and_store,
    training_org,
)
from app.models.user import User
from app.workers.celery_app import celery_app
from app.workers.tasks import train_ml_model_task

ML_AVAILABLE = TF_AVAILABLE

router = APIRouter(prefix="/ml", tags=["Machine Learning"])


# Bound magnitudes before float32 conversion and squared norms.
Reading = Annotated[FiniteFloat, Field(ge=-1e12, le=1e12)]
NonNegativeReading = Annotated[FiniteFloat, Field(ge=0, le=1e12)]
Vector = Annotated[List[Reading], Field(min_length=3, max_length=3)]
Samples = Annotated[List[Vector], Field(min_length=1, max_length=10000)]


class ChannelMeasurement(BaseModel):
    """Channel measurement for prediction."""
    coherence_bandwidth_hz: NonNegativeReading
    delay_spread_s: NonNegativeReading
    doppler_shift_hz: Reading
    path_loss_db: Reading
    snr_db: Reading


class ChannelPredictionRequest(BaseModel):
    """Request for channel prediction."""
    recent_measurements: List[ChannelMeasurement] = Field(
        ...,
        min_length=1, max_length=10000,
        description="Recent channel measurements (at least 10 for LSTM)"
    )


class ChannelPredictionResponse(BaseModel):
    """Response from channel prediction."""
    predicted_channel: Dict[str, float]
    confidence: float
    recommendation: str
    model_status: str = "ml"  # "ml" | "analytic_fallback"


class INSCorrectionRequest(BaseModel):
    """Request for INS error correction."""
    gyro_readings: Samples = Field(..., description="Recent gyro measurements (N, 3)")
    accel_readings: Samples = Field(..., description="Recent accel measurements (N, 3)")
    current_position: Vector = Field(..., description="Current INS position (3,)")
    current_velocity: Vector = Field(..., description="Current INS velocity (3,)")
    current_attitude: Vector = Field(..., description="Current INS attitude - Euler angles (3,)")
    depth: Reading
    mission_duration: NonNegativeReading = Field(description="Elapsed seconds")

    @model_validator(mode="after")
    def paired_history(self) -> Self:
        if len(self.gyro_readings) != len(self.accel_readings):
            raise ValueError("Gyro and accelerometer histories must have equal lengths")
        return self


class INSCorrectionResponse(BaseModel):
    """Response from INS correction."""
    corrected_position: List[float]
    corrected_velocity: List[float]
    corrected_attitude: List[float]
    predicted_errors: Dict[str, List[float]]
    confidence: float
    model_status: str = "ml"  # "ml" | "analytic_fallback"


class SensorReadingRequest(BaseModel):
    """Sensor reading for anomaly detection."""
    timestamp: FiniteFloat
    gyro: Vector = Field(..., description="Gyro reading (3,)")
    accel: Vector = Field(..., description="Accel reading (3,)")
    dvl_velocity: Vector = Field(..., description="DVL velocity (3,)")
    dvl_altitude: Reading
    dvl_bottom_lock: bool
    depth: Reading = Field(description="Vertical coordinate or positive depth in meters")
    pressure: NonNegativeReading = Field(description="Gauge pressure above the surface")
    pressure_unit: Optional[Literal["bar", "Pa"]] = Field(
        None, description="Specify explicitly. Legacy negative depths used bar, positive depths Pa."
    )
    acoustic_ranges: Optional[List[Reading]] = Field(None, max_length=1024)

    @property
    def gauge_bar(self) -> float:
        unit = self.pressure_unit or ("bar" if self.depth < 0 else "Pa")
        return self.pressure if unit == "bar" else self.pressure / 100000.0


class AnomalyDetectionResponse(BaseModel):
    """Response from anomaly detection."""
    is_anomaly: bool
    anomaly_score: float
    reconstruction_error: Optional[float]
    indicators: Optional[Dict[str, float]] = None
    severity: str  # "normal", "warning", "critical"
    model_status: str = "ml"  # "ml" | "analytic_fallback"


# Global model instances (would be loaded at startup in production)
_channel_predictor: Optional[UnderwaterChannelPredictor] = None
_ins_corrector: Optional[INSErrorCorrectionModel] = None
_anomaly_detector: Optional[SensorAutoencoder] = None


def get_channel_predictor():
    """Get or create channel predictor model."""
    global _channel_predictor

    if not ML_AVAILABLE:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="ML models not available. Install TensorFlow."
        )

    if _channel_predictor is None:
        _channel_predictor = UnderwaterChannelPredictor(
            sequence_length=10,
            prediction_horizon=5
        )
        # In production, load pre-trained model
        # _channel_predictor.load("models/channel_predictor.h5")

    return _channel_predictor


def get_ins_corrector():
    """Get or create INS corrector model."""
    global _ins_corrector

    if not ML_AVAILABLE:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="ML models not available. Install TensorFlow."
        )

    if _ins_corrector is None:
        _ins_corrector = INSErrorCorrectionModel(sequence_length=100)
        # In production, load pre-trained model
        # _ins_corrector.load("models/ins_error_correction.h5")

    return _ins_corrector


def get_anomaly_detector():
    """Get or create anomaly detector model."""
    global _anomaly_detector

    if not ML_AVAILABLE:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="ML models not available. Install TensorFlow."
        )

    if _anomaly_detector is None:
        _anomaly_detector = SensorAutoencoder(latent_dim=16)
        # In production, load pre-trained model
        # _anomaly_detector.load("models/anomaly_detector.h5")

    return _anomaly_detector


# API Endpoints

@router.post("/channel/predict", response_model=ChannelPredictionResponse)
def predict_channel_state(
    request: ChannelPredictionRequest,
    current_user: Optional[User] = Depends(get_optional_user)
):
    """
    Estimate channel state with a trained model or weighted persistence.

    Uses recent channel measurements to predict future channel characteristics.
    Useful for adaptive modulation and coding.
    """
    # Convert measurements to dict format
    measurements = [m.model_dump() for m in request.recent_measurements]

    prediction = None
    model_status = "ml"
    if ML_AVAILABLE:
        try:
            model = get_channel_predictor()
            if model.is_trained:
                prediction = model.predict_next_channel_state(measurements)
        except Exception:
            prediction = None

    if prediction is None:
        # Analytic fallback: trend-persistence forecast from the recent
        # measurement history (linearly weighted toward the latest).
        model_status = "analytic_fallback"
        recent = measurements[-3:]
        weights = [0.2, 0.3, 0.5][-len(recent):]
        wsum = sum(weights)

        def blend(key: str) -> float:
            return sum(m[key] * w for m, w in zip(recent, weights)) / wsum

        prediction = {
            'coherence_bandwidth_hz': blend('coherence_bandwidth_hz'),
            'delay_spread_s': blend('delay_spread_s'),
            'doppler_shift_hz': blend('doppler_shift_hz'),
            'path_loss_db': blend('path_loss_db'),
            'snr_db': blend('snr_db'),
            'prediction_horizon_s': 0.5,
            'confidence': 0.6,  # persistence forecasts are honest but weak
        }

    # Generate recommendation based on prediction
    if prediction['coherence_bandwidth_hz'] < 5000:
        recommendation = "Use OFDM or equalization for frequency-selective channel"
    elif abs(prediction['doppler_shift_hz']) > 20:
        recommendation = "High Doppler - use Doppler compensation and pilot symbols"
    elif prediction['snr_db'] < 10:
        recommendation = "Low SNR - reduce data rate, use robust modulation (BPSK/QPSK)"
    else:
        recommendation = "Channel conditions good - can use higher-order modulation"

    return ChannelPredictionResponse(
        predicted_channel=prediction,
        confidence=prediction['confidence'],
        model_status=model_status,
        recommendation=recommendation
    )


@router.post("/ins/correct", response_model=INSCorrectionResponse)
def correct_ins_errors(
    request: INSCorrectionRequest,
    current_user: Optional[User] = Depends(get_optional_user)
):
    """
    Estimate corrections to INS measurements.

    The analytic example assumes a level, steady platform and -9.81 m/s² on z.
    """
    # Convert to numpy arrays
    gyro_readings = np.array(request.gyro_readings, dtype=np.float32)
    accel_readings = np.array(request.accel_readings, dtype=np.float32)
    position = np.array(request.current_position, dtype=np.float32)
    velocity = np.array(request.current_velocity, dtype=np.float32)
    attitude = np.array(request.current_attitude, dtype=np.float32)

    corrected = None
    model_status = "ml"
    if ML_AVAILABLE:
        try:
            model = get_ins_corrector()
            if model.is_trained:
                corrected = model.correct_ins_estimate(
                    ins_position=position,
                    ins_velocity=velocity,
                    ins_attitude=attitude,
                    gyro_readings=gyro_readings,
                    accel_readings=accel_readings,
                    depth=request.depth,
                    mission_duration=request.mission_duration,
                )
        except Exception:
            corrected = None

    if corrected is None:
        # Physics fallback: estimate residual sensor biases from the mean of
        # the recent IMU window (gravity removed on the accel z-axis) and
        # propagate the classic dead-reckoning error growth:
        # dp = 0.5*b_a*t^2 (accel bias) + coupling from the gyro bias.
        model_status = "analytic_fallback"
        t = float(request.mission_duration)

        accel_mean = accel_readings.mean(axis=0) if accel_readings.size else np.zeros(3, dtype=np.float32)
        gyro_mean = gyro_readings.mean(axis=0) if gyro_readings.size else np.zeros(3, dtype=np.float32)
        accel_bias = accel_mean - np.array([0.0, 0.0, -9.81], dtype=np.float32)
        gyro_bias = gyro_mean

        pos_err = 0.5 * accel_bias * min(t, 3600.0) ** 2 * 1e-4 + gyro_bias * min(t, 3600.0) * 5.0
        vel_err = accel_bias * min(t, 3600.0) * 1e-2
        att_err = gyro_bias * min(t, 3600.0) * 1e-1

        err_mag = float(np.linalg.norm(pos_err))
        corrected = {
            'position': position - pos_err,
            'velocity': velocity - vel_err,
            'attitude': attitude - att_err,
            'predicted_errors': {
                'position_error': pos_err,
                'velocity_error': vel_err,
                'attitude_error': att_err,
            },
            'confidence': float(np.clip(1.0 / (1.0 + err_mag / 50.0), 0.1, 0.75)),
        }

    return INSCorrectionResponse(
        corrected_position=np.asarray(corrected['position']).tolist(),
        corrected_velocity=np.asarray(corrected['velocity']).tolist(),
        corrected_attitude=np.asarray(corrected['attitude']).tolist(),
        predicted_errors={
            'position': np.asarray(corrected['predicted_errors']['position_error']).tolist(),
            'velocity': np.asarray(corrected['predicted_errors']['velocity_error']).tolist(),
            'attitude': np.asarray(corrected['predicted_errors']['attitude_error']).tolist()
        },
        confidence=corrected['confidence'],
        model_status=model_status,
    )


@router.post("/anomaly/detect", response_model=AnomalyDetectionResponse)
def detect_sensor_anomaly(
    request: SensorReadingRequest,
    current_user: Optional[User] = Depends(get_optional_user)
):
    """
    Check a single sensor sample with a trained model or instrument envelopes.

    Returns anomaly detection result with severity level.
    """
    result = None
    model_status = "ml"
    if ML_AVAILABLE:
        try:
            model = get_anomaly_detector()
            if model.is_trained:
                reading = SensorReading(
                    timestamp=request.timestamp,
                    gyro=np.array(request.gyro, dtype=np.float32),
                    accel=np.array(request.accel, dtype=np.float32),
                    dvl_velocity=np.array(request.dvl_velocity, dtype=np.float32),
                    dvl_altitude=request.dvl_altitude,
                    dvl_bottom_lock=request.dvl_bottom_lock,
                    depth=-abs(request.depth),
                    pressure=request.gauge_bar,
                    acoustic_ranges=request.acoustic_ranges
                )
                is_anom, score = model.is_anomaly(reading)
                result = (is_anom, score, model.compute_reconstruction_error(reading))
        except Exception:
            result = None

    indicators = None
    if result is None:
        # Ratios to illustrative limits, not standard deviations. A single
        # packet cannot diagnose stuck instruments or validate acoustic ranges.
        model_status = "analytic_fallback"
        dvl_peak = max(map(abs, request.dvl_velocity))
        indicators = {
            "gyro": max(map(abs, request.gyro)) / 0.5,
            "acceleration": abs(float(np.linalg.norm(request.accel)) - 9.81) / 2.0,
            "dvl_velocity": dvl_peak / 3.0,
            "negative_altitude": max(0.0, -request.dvl_altitude),
            "depth_pressure": abs(abs(request.depth) - request.gauge_bar * 10.0) / 10.0,
            "velocity_without_lock": 1.5 if not request.dvl_bottom_lock and dvl_peak > 0.01 else 0.0,
        }
        score = max(indicators.values())
        result = (score > 1.0, score, None)

    is_anomalous, anomaly_score, reconstruction_error = result

    # Determine severity
    if not is_anomalous:
        severity = "normal"
    elif anomaly_score < 2.0:
        severity = "warning"
    else:
        severity = "critical"

    return AnomalyDetectionResponse(
        is_anomaly=is_anomalous,
        anomaly_score=float(anomaly_score),
        reconstruction_error=reconstruction_error,
        indicators=indicators,
        severity=severity,
        model_status=model_status,
    )


class TrainModelRequest(BaseModel):
    """Request to train an ML model."""
    num_samples: int = Field(1000, ge=100, le=50000, description="Number of training samples")
    epochs: int = Field(50, ge=10, le=500, description="Number of training epochs")
    batch_size: int = Field(32, ge=8, le=256, description="Training batch size")
    organization_id: Optional[int] = Field(None, ge=1, le=2147483647, description="Organization to associate model with")
    async_training: bool = Field(True, description="Run training asynchronously via Celery")


def _train(
    model_type: str, request: TrainModelRequest, current_user: User, db: Session
) -> dict:
    org_id = request.organization_id or 0
    if org_id:
        require_org_engineer(db, current_user, org_id)
    if not ML_AVAILABLE:
        raise HTTPException(status_code=503, detail="Training requires TensorFlow")

    config = request.model_dump(include={"num_samples", "epochs", "batch_size"})
    if model_type == "channel_predictor":
        config.update(sequence_length=10, prediction_horizon=5)
    elif model_type == "ins_correction":
        config["sequence_length"] = 100

    task_id = new_training_id(current_user.id, org_id)
    args = (model_type, config, current_user.id, org_id)
    if request.async_training:
        try:
            train_ml_model_task.apply_async(args=args, task_id=task_id)
        except (OperationalError, RedisError) as exc:
            raise HTTPException(status_code=503, detail="Training queue unavailable") from exc
        return {
            "status": "training_queued",
            "task_id": task_id,
            "dataset": "synthetic",
            "message": "Use /ml/training/{task_id}/status to check progress.",
        }

    # A tenant's exercise must not replace a shared prediction model.
    result = train_and_store(*args, training_id=task_id)
    return {
        "status": "success",
        "training_id": task_id,
        "dataset": "synthetic",
        **result["training_history"],
    }


@router.post("/channel/train")
def train_channel_predictor(
    request: TrainModelRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Train a private channel predictor on synthetic data."""
    return _train("channel_predictor", request, current_user, db)


@router.post("/ins/train")
def train_ins_corrector(
    request: TrainModelRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Train a private INS corrector on synthetic data."""
    return _train("ins_correction", request, current_user, db)


@router.post("/anomaly/train")
def train_anomaly_detector(
    request: TrainModelRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Train a private detector using only normal synthetic observations."""
    return _train("anomaly_detector", request, current_user, db)


def _authorize_training(task_id: str, current_user: User, db: Session) -> None:
    try:
        org_id = training_org(task_id, current_user.id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Training job not found") from exc
    if org_id:
        require_org_engineer(db, current_user, org_id)


@router.get("/training/{task_id}/status")
def get_training_status(
    task_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return the owner's async progress without exposing broker errors or paths."""
    _authorize_training(task_id, current_user, db)
    try:
        task = celery_app.AsyncResult(task_id)
        state = task.status
        info = task.info if state in {"SUCCESS", "TRAINING"} else None
    except RedisError as exc:
        raise HTTPException(status_code=503, detail="Training status unavailable") from exc
    response = {"task_id": task_id, "status": state}
    if state == "PENDING":
        response["message"] = "Task is waiting to start or its status has expired"
    elif state == "TRAINING" and isinstance(info, dict):
        response.update(phase=info.get("phase"), model_type=info.get("model_type"))
    elif state == "SUCCESS":
        if (
            not isinstance(info, dict)
            or info.get("training_id") != task_id
            or info.get("status") != "completed"
            or info.get("model_type") not in MODEL_TYPES
        ):
            raise HTTPException(status_code=404, detail="Training job not found")
        response["result"] = {
            key: info.get(key)
            for key in ("training_id", "status", "model_type", "dataset", "training_history")
        }
    elif state in {"FAILURE", "REVOKED"}:
        response["error"] = "Training did not complete"
    return response


@router.get("/training/{task_id}/download", response_class=Response)
def download_training_bundle(
    task_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Download this caller's Keras checkpoint, configuration and training summary."""
    _authorize_training(task_id, current_user, db)
    try:
        data = get_storage_service().get_ml_model(bundle_key(task_id, current_user.id))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Training bundle unavailable") from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Model storage unavailable") from exc
    return Response(
        data,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{task_id}.zip"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/models/status")
def get_models_status(current_user: User = Depends(get_current_user)):
    """
    Get status of all ML models.

    Returns information about loaded models and their training state.
    """
    return {
        "ml_available": ML_AVAILABLE,
        "models": {
            "channel_predictor": {
                "loaded": _channel_predictor is not None,
                "trained": _channel_predictor.is_trained if _channel_predictor else False,
                "sequence_length": _channel_predictor.sequence_length if _channel_predictor else None
            },
            "ins_corrector": {
                "loaded": _ins_corrector is not None,
                "trained": _ins_corrector.is_trained if _ins_corrector else False,
                "sequence_length": _ins_corrector.sequence_length if _ins_corrector else None
            },
            "anomaly_detector": {
                "loaded": _anomaly_detector is not None,
                "trained": _anomaly_detector.is_trained if _anomaly_detector else False,
                "threshold": float(_anomaly_detector.threshold) if _anomaly_detector and _anomaly_detector.threshold else None
            }
        }
    }


@router.get("/demo")
def ml_demo_info():
    """
    Get information about ML capabilities.

    Public endpoint (no authentication required).
    """
    return {
        "available": ML_AVAILABLE,
        "default_mode": "analytic_fallback",
        "training_data": "synthetic",
        "models": [
            {
                "name": "Underwater Channel Predictor",
                "type": "LSTM",
                "description": "Predicts future channel state for adaptive modulation",
                "inputs": "Recent channel measurements (coherence BW, delay spread, Doppler, SNR)",
                "outputs": "Predicted channel characteristics",
                "use_case": "Proactive link adaptation, resource allocation"
            },
            {
                "name": "INS Error Corrector",
                "type": "CNN + Dense Neural Network",
                "description": "Learns and corrects systematic INS drift patterns",
                "inputs": "IMU time series, mission context",
                "outputs": "Position/velocity/attitude error predictions",
                "use_case": "Compare estimated offsets on a synthetic trajectory"
            },
            {
                "name": "Sensor Anomaly Detector",
                "type": "Autoencoder",
                "description": "Detects anomalous sensor readings",
                "inputs": "Multi-sensor readings (IMU, DVL, pressure, acoustic)",
                "outputs": "Anomaly score and severity",
                "use_case": "Fault detection, data quality monitoring"
            }
        ],
        "endpoints": {
            "prediction": f"{settings.API_V1_PREFIX}/ml/channel/predict",
            "correction": f"{settings.API_V1_PREFIX}/ml/ins/correct",
            "anomaly_detection": f"{settings.API_V1_PREFIX}/ml/anomaly/detect",
            "training": [f"{settings.API_V1_PREFIX}/ml/channel/train", f"{settings.API_V1_PREFIX}/ml/ins/train", f"{settings.API_V1_PREFIX}/ml/anomaly/train"]
        }
    }
