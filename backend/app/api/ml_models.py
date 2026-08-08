"""
ML Models API Endpoints

Provides REST API for ML-enhanced navigation and communications:
- Channel prediction
- INS error correction
- Anomaly detection
- Model training and evaluation
"""

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File
from sqlalchemy.orm import Session
from typing import Dict, Any, List, Optional
import numpy as np
from pydantic import BaseModel, Field

from app.core.security import get_current_user, get_optional_user
from app.db.session import get_db
from app.models.user import User

# Import ML models
try:
    from app.ml import UnderwaterChannelPredictor, generate_synthetic_channel_data, TF_AVAILABLE
    from app.ml.ins_error_correction import INSErrorCorrectionModel, generate_synthetic_ins_training_data
    from app.ml.anomaly_detection import SensorAnomalyDetector, SensorReading, generate_synthetic_sensor_data
    ML_AVAILABLE = TF_AVAILABLE
except ImportError:
    ML_AVAILABLE = False


router = APIRouter(prefix="/ml", tags=["Machine Learning"])


# Request/Response Models
class ChannelMeasurement(BaseModel):
    """Channel measurement for prediction."""
    coherence_bandwidth_hz: float
    delay_spread_s: float
    doppler_shift_hz: float
    path_loss_db: float
    snr_db: float


class ChannelPredictionRequest(BaseModel):
    """Request for channel prediction."""
    recent_measurements: List[ChannelMeasurement] = Field(
        ...,
        min_items=1,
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
    gyro_readings: List[List[float]] = Field(..., description="Recent gyro measurements (N, 3)")
    accel_readings: List[List[float]] = Field(..., description="Recent accel measurements (N, 3)")
    current_position: List[float] = Field(..., description="Current INS position (3,)")
    current_velocity: List[float] = Field(..., description="Current INS velocity (3,)")
    current_attitude: List[float] = Field(..., description="Current INS attitude - Euler angles (3,)")
    depth: float
    mission_duration: float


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
    timestamp: float
    gyro: List[float] = Field(..., description="Gyro reading (3,)")
    accel: List[float] = Field(..., description="Accel reading (3,)")
    dvl_velocity: List[float] = Field(..., description="DVL velocity (3,)")
    dvl_altitude: float
    dvl_bottom_lock: bool
    depth: float
    pressure: float
    acoustic_ranges: Optional[List[float]] = None


class AnomalyDetectionResponse(BaseModel):
    """Response from anomaly detection."""
    is_anomaly: bool
    anomaly_score: float
    reconstruction_error: float
    severity: str  # "normal", "warning", "critical"
    model_status: str = "ml"  # "ml" | "analytic_fallback"


# Global model instances (would be loaded at startup in production)
_channel_predictor: Optional[UnderwaterChannelPredictor] = None
_ins_corrector: Optional[INSErrorCorrectionModel] = None
_anomaly_detector: Optional[SensorAnomalyDetector] = None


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
        _anomaly_detector = SensorAnomalyDetector(latent_dim=16)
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
    Predict future underwater channel state using LSTM.

    Uses recent channel measurements to predict future channel characteristics.
    Useful for adaptive modulation and coding.
    """
    # Convert measurements to dict format
    measurements = [m.dict() for m in request.recent_measurements]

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
        # measurement history (exponentially weighted toward the latest).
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
    elif prediction['doppler_shift_hz'] > 20:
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
    Apply ML-based correction to INS estimates.

    Uses learned patterns to predict and correct INS drift errors.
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
        t = float(max(request.mission_duration, 1.0))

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
    Detect anomalous sensor readings using autoencoder.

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
                    depth=request.depth,
                    pressure=request.pressure,
                    acoustic_ranges=request.acoustic_ranges
                )
                is_anom, score = model.is_anomaly(reading)
                result = (is_anom, score, model.compute_reconstruction_error(reading))
        except Exception:
            result = None

    if result is None:
        # Statistical fallback: z-scores against nominal AUV operating
        # envelopes. Not a learned detector, but catches gross sensor
        # faults (stuck values, spikes, physically impossible readings).
        model_status = "analytic_fallback"
        gyro = np.array(request.gyro, dtype=np.float32)
        accel = np.array(request.accel, dtype=np.float32)
        dvl_v = np.array(request.dvl_velocity, dtype=np.float32)

        z_scores = [
            float(np.max(np.abs(gyro)) / 0.5),                       # rad/s envelope
            float(abs(np.linalg.norm(accel) - 9.81) / 2.0),          # |f| should be ~g
            float(np.max(np.abs(dvl_v)) / 3.0),                      # m/s envelope
            float(max(0.0, -request.dvl_altitude) / 1.0),            # negative altitude
            float(abs(request.depth - request.pressure / 10000.0) / 10.0)
            if request.pressure else 0.0,                            # depth/pressure agreement
        ]
        if not request.dvl_bottom_lock and abs(float(np.max(np.abs(dvl_v)))) > 0.01:
            z_scores.append(1.5)  # velocity reported without bottom lock

        score = max(z_scores)
        result = (score > 1.0, score, score)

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
        reconstruction_error=float(reconstruction_error),
        severity=severity,
        model_status=model_status,
    )


class TrainModelRequest(BaseModel):
    """Request to train an ML model."""
    num_samples: int = Field(1000, ge=100, le=50000, description="Number of training samples")
    epochs: int = Field(50, ge=10, le=500, description="Number of training epochs")
    batch_size: int = Field(32, ge=8, le=256, description="Training batch size")
    organization_id: Optional[int] = Field(None, description="Organization to associate model with")
    async_training: bool = Field(True, description="Run training asynchronously via Celery")


@router.post("/channel/train")
def train_channel_predictor(
    request: TrainModelRequest,
    current_user: User = Depends(get_current_user)
):
    """
    Train channel predictor on synthetic data.

    If async_training is True, queues a Celery task and returns immediately.
    In production, this would train on real mission data.
    """
    if not ML_AVAILABLE:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="ML models not available"
        )

    training_config = {
        "num_samples": request.num_samples,
        "epochs": request.epochs,
        "batch_size": request.batch_size,
        "sequence_length": 10,
        "prediction_horizon": 5,
    }

    if request.async_training:
        # Queue async training task
        from app.workers.tasks import train_ml_model_task
        task = train_ml_model_task.delay(
            "channel_predictor",
            training_config,
            current_user.id,
            request.organization_id or 0
        )
        return {
            "status": "training_queued",
            "task_id": task.id,
            "message": "Training has been queued. Use /ml/training/{task_id}/status to check progress."
        }

    # Synchronous training
    X_train, y_train = generate_synthetic_channel_data(
        num_samples=request.num_samples,
        sequence_length=10,
        prediction_horizon=5
    )

    model = UnderwaterChannelPredictor()
    history = model.train(
        X_train, y_train,
        validation_split=0.2,
        epochs=request.epochs,
        batch_size=request.batch_size
    )

    global _channel_predictor
    _channel_predictor = model

    return {
        "status": "success",
        "final_val_loss": float(history['val_loss'][-1]),
        "final_val_mae": float(history['val_mae'][-1]),
        "epochs_trained": len(history['loss'])
    }


@router.post("/ins/train")
def train_ins_corrector(
    request: TrainModelRequest,
    current_user: User = Depends(get_current_user)
):
    """
    Train INS error corrector on synthetic data.

    If async_training is True, queues a Celery task and returns immediately.
    In production, this would train on real mission data with ground truth.
    """
    if not ML_AVAILABLE:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="ML models not available"
        )

    training_config = {
        "num_samples": request.num_samples,
        "epochs": request.epochs,
        "batch_size": request.batch_size,
        "sequence_length": 100,
    }

    if request.async_training:
        from app.workers.tasks import train_ml_model_task
        task = train_ml_model_task.delay(
            "ins_correction",
            training_config,
            current_user.id,
            request.organization_id or 0
        )
        return {
            "status": "training_queued",
            "task_id": task.id,
            "message": "Training has been queued. Use /ml/training/{task_id}/status to check progress."
        }

    # Synchronous training
    training_samples = generate_synthetic_ins_training_data(
        num_samples=request.num_samples,
        sequence_length=100
    )

    model = INSErrorCorrectionModel()
    history = model.train(
        training_samples,
        validation_split=0.2,
        epochs=request.epochs,
        batch_size=request.batch_size
    )

    global _ins_corrector
    _ins_corrector = model

    return {
        "status": "success",
        "final_val_position_loss": float(history['val_position_error_loss'][-1]),
        "final_val_velocity_loss": float(history['val_velocity_error_loss'][-1]),
        "final_val_attitude_loss": float(history['val_attitude_error_loss'][-1]),
        "epochs_trained": len(history['loss'])
    }


@router.post("/anomaly/train")
def train_anomaly_detector(
    request: TrainModelRequest,
    current_user: User = Depends(get_current_user)
):
    """
    Train anomaly detector on synthetic normal sensor data.

    If async_training is True, queues a Celery task and returns immediately.
    In production, this would train on real mission data (normal operations only).
    """
    if not ML_AVAILABLE:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="ML models not available"
        )

    training_config = {
        "num_samples": request.num_samples,
        "epochs": request.epochs,
        "batch_size": request.batch_size,
    }

    if request.async_training:
        from app.workers.tasks import train_ml_model_task
        task = train_ml_model_task.delay(
            "anomaly_detector",
            training_config,
            current_user.id,
            request.organization_id or 0
        )
        return {
            "status": "training_queued",
            "task_id": task.id,
            "message": "Training has been queued. Use /ml/training/{task_id}/status to check progress."
        }

    # Synchronous training
    normal_readings, _ = generate_synthetic_sensor_data(
        num_normal=request.num_samples,
        num_anomalous=0
    )

    model = SensorAnomalyDetector()
    history = model.train(
        normal_readings,
        validation_split=0.2,
        epochs=request.epochs,
        batch_size=request.batch_size
    )

    global _anomaly_detector
    _anomaly_detector = model

    return {
        "status": "success",
        "final_val_loss": float(history['val_loss'][-1]),
        "threshold": float(model.threshold),
        "epochs_trained": len(history['loss'])
    }


@router.get("/training/{task_id}/status")
def get_training_status(
    task_id: str,
    current_user: User = Depends(get_current_user)
):
    """
    Get the status of an async training task.

    Returns current status, progress, and results if complete.
    """
    from celery.result import AsyncResult

    task_result = AsyncResult(task_id)

    response = {
        "task_id": task_id,
        "status": task_result.status,
    }

    if task_result.status == "PENDING":
        response["message"] = "Task is waiting to start"
    elif task_result.status == "TRAINING":
        if task_result.info and isinstance(task_result.info, dict):
            response["phase"] = task_result.info.get("phase")
            response["model_type"] = task_result.info.get("model_type")
    elif task_result.status == "SUCCESS":
        response["result"] = task_result.result
    elif task_result.status == "FAILURE":
        response["error"] = str(task_result.result) if task_result.result else "Unknown error"

    return response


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
                "use_case": "Enhanced navigation accuracy beyond traditional EKF"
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
            "prediction": "/api/ml/channel/predict",
            "correction": "/api/ml/ins/correct",
            "anomaly_detection": "/api/ml/anomaly/detect",
            "training": ["/api/ml/channel/train", "/api/ml/ins/train", "/api/ml/anomaly/train"]
        }
    }
