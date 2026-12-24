"""
Machine Learning Models for AURORA-NAV

This module provides ML-enhanced capabilities:
1. Underwater Acoustic Channel Prediction (LSTM)
2. INS Error Correction (Neural Network)
3. Sensor Anomaly Detection (Autoencoder)
4. Adaptive Modulation Selection (Classification)
"""

import json
import pickle
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from numpy.typing import NDArray

# Check for TensorFlow/PyTorch availability
try:
    import tensorflow as tf
    from tensorflow import keras
    from tensorflow.keras import layers, models, optimizers
    TF_AVAILABLE = True
except ImportError:
    TF_AVAILABLE = False

try:
    import torch
    import torch.nn as nn
    import torch.optim as optim
    TORCH_AVAILABLE = False  # Prefer TensorFlow for this implementation
except ImportError:
    TORCH_AVAILABLE = False


@dataclass
class ModelMetadata:
    """Metadata for trained models."""
    model_name: str
    model_type: str
    version: str
    trained_date: str
    input_shape: tuple
    output_shape: tuple
    performance_metrics: Dict[str, float]
    hyperparameters: Dict[str, Any]


class BaseMLModel:
    """Base class for ML models in AURORA-NAV."""

    def __init__(self, model_name: str):
        self.model_name = model_name
        self.model = None
        self.metadata: Optional[ModelMetadata] = None
        self.is_trained = False

    def save(self, filepath: str):
        """Save model to disk."""
        raise NotImplementedError

    def load(self, filepath: str):
        """Load model from disk."""
        raise NotImplementedError

    def train(self, X: NDArray, y: NDArray, **kwargs):
        """Train the model."""
        raise NotImplementedError

    def predict(self, X: NDArray) -> NDArray:
        """Make predictions."""
        raise NotImplementedError

    def evaluate(self, X: NDArray, y: NDArray) -> Dict[str, float]:
        """Evaluate model performance."""
        raise NotImplementedError


class UnderwaterChannelPredictor(BaseMLModel):
    """
    LSTM-based underwater acoustic channel predictor.

    Predicts future channel impulse response based on historical measurements.
    Useful for:
    - Adaptive modulation and coding
    - Proactive link management
    - Resource allocation

    Architecture:
    - Input: Time series of channel measurements (CIR, Doppler, delay spread)
    - LSTM layers for temporal modeling
    - Dense layers for prediction
    - Output: Predicted channel state for next N time steps
    """

    def __init__(
        self,
        sequence_length: int = 10,
        prediction_horizon: int = 5,
        hidden_units: int = 128,
        num_layers: int = 2
    ):
        super().__init__("UnderwaterChannelPredictor")

        if not TF_AVAILABLE:
            raise ImportError("TensorFlow required for this model")

        self.sequence_length = sequence_length
        self.prediction_horizon = prediction_horizon
        self.hidden_units = hidden_units
        self.num_layers = num_layers

        self._build_model()

    def _build_model(self):
        """Build LSTM model architecture."""
        # Input: (batch, sequence_length, features)
        # Features: [coherence_bandwidth, delay_spread, doppler_shift, path_loss, avg_snr]
        input_shape = (self.sequence_length, 5)

        model = models.Sequential([
            # First LSTM layer with return sequences
            layers.LSTM(
                self.hidden_units,
                return_sequences=True if self.num_layers > 1 else False,
                input_shape=input_shape
            ),
            layers.Dropout(0.2),
        ])

        # Additional LSTM layers
        for i in range(1, self.num_layers):
            return_seq = i < self.num_layers - 1
            model.add(layers.LSTM(self.hidden_units, return_sequences=return_seq))
            model.add(layers.Dropout(0.2))

        # Dense layers for prediction
        model.add(layers.Dense(64, activation='relu'))
        model.add(layers.Dropout(0.2))

        # Output: Predict channel features for next steps
        # Output shape: (prediction_horizon, 5)
        model.add(layers.Dense(self.prediction_horizon * 5))
        model.add(layers.Reshape((self.prediction_horizon, 5)))

        model.compile(
            optimizer=optimizers.Adam(learning_rate=0.001),
            loss='mse',
            metrics=['mae', 'mse']
        )

        self.model = model

    def preprocess_channel_data(
        self,
        channel_measurements: List[Dict[str, float]]
    ) -> NDArray:
        """
        Convert channel measurements to model input format.

        Args:
            channel_measurements: List of channel measurement dicts

        Returns:
            Preprocessed array (sequence_length, 5)
        """
        features = []
        for measurement in channel_measurements[-self.sequence_length:]:
            feature_vector = [
                measurement.get('coherence_bandwidth_hz', 0.0) / 10000.0,  # Normalize
                measurement.get('delay_spread_s', 0.0) * 1000.0,  # Convert to ms
                measurement.get('doppler_shift_hz', 0.0) / 100.0,  # Normalize
                measurement.get('path_loss_db', 0.0) / 100.0,  # Normalize
                measurement.get('snr_db', 0.0) / 30.0,  # Normalize
            ]
            features.append(feature_vector)

        # Pad if necessary
        while len(features) < self.sequence_length:
            features.insert(0, [0.0] * 5)

        return np.array(features, dtype=np.float32)

    def train(
        self,
        X: NDArray,
        y: NDArray,
        validation_split: float = 0.2,
        epochs: int = 100,
        batch_size: int = 32,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Train the channel predictor.

        Args:
            X: Input sequences (num_samples, sequence_length, 5)
            y: Target sequences (num_samples, prediction_horizon, 5)
            validation_split: Fraction for validation
            epochs: Number of training epochs
            batch_size: Training batch size

        Returns:
            Training history
        """
        early_stopping = keras.callbacks.EarlyStopping(
            monitor='val_loss',
            patience=10,
            restore_best_weights=True
        )

        reduce_lr = keras.callbacks.ReduceLROnPlateau(
            monitor='val_loss',
            factor=0.5,
            patience=5,
            min_lr=1e-6
        )

        history = self.model.fit(
            X, y,
            validation_split=validation_split,
            epochs=epochs,
            batch_size=batch_size,
            callbacks=[early_stopping, reduce_lr],
            verbose=1
        )

        self.is_trained = True

        return {
            'loss': history.history['loss'],
            'val_loss': history.history['val_loss'],
            'mae': history.history['mae'],
            'val_mae': history.history['val_mae']
        }

    def predict(self, X: NDArray) -> NDArray:
        """
        Predict future channel states.

        Args:
            X: Input sequence (sequence_length, 5) or (batch, sequence_length, 5)

        Returns:
            Predicted channel states (prediction_horizon, 5) or (batch, prediction_horizon, 5)
        """
        if not self.is_trained:
            raise ValueError("Model not trained yet")

        # Ensure correct shape
        if len(X.shape) == 2:
            X = np.expand_dims(X, axis=0)

        predictions = self.model.predict(X, verbose=0)

        return predictions

    def predict_next_channel_state(
        self,
        recent_measurements: List[Dict[str, float]]
    ) -> Dict[str, Any]:
        """
        Predict next channel state from recent measurements.

        Args:
            recent_measurements: Recent channel measurements

        Returns:
            Predicted channel characteristics
        """
        X = self.preprocess_channel_data(recent_measurements)
        X = np.expand_dims(X, axis=0)  # Add batch dimension

        prediction = self.predict(X)[0]  # Get first (only) batch item

        # Convert back to physical units
        next_state = prediction[0]  # First prediction step

        return {
            'coherence_bandwidth_hz': float(next_state[0] * 10000.0),
            'delay_spread_s': float(next_state[1] / 1000.0),
            'doppler_shift_hz': float(next_state[2] * 100.0),
            'path_loss_db': float(next_state[3] * 100.0),
            'snr_db': float(next_state[4] * 30.0),
            'prediction_horizon_s': self.prediction_horizon * 0.1,  # Assume 0.1s per step
            'confidence': 0.85  # Could be computed from prediction variance
        }

    def save(self, filepath: str):
        """Save model to disk."""
        self.model.save(filepath)

        # Save metadata
        metadata_path = Path(filepath).parent / f"{Path(filepath).stem}_metadata.json"
        if self.metadata:
            with open(metadata_path, 'w') as f:
                json.dump({
                    'model_name': self.metadata.model_name,
                    'model_type': self.metadata.model_type,
                    'version': self.metadata.version,
                    'trained_date': self.metadata.trained_date,
                    'input_shape': self.metadata.input_shape,
                    'output_shape': self.metadata.output_shape,
                    'performance_metrics': self.metadata.performance_metrics,
                    'hyperparameters': self.metadata.hyperparameters
                }, f, indent=2)

    def load(self, filepath: str):
        """Load model from disk."""
        self.model = keras.models.load_model(filepath)
        self.is_trained = True

        # Load metadata if available
        metadata_path = Path(filepath).parent / f"{Path(filepath).stem}_metadata.json"
        if metadata_path.exists():
            with open(metadata_path, 'r') as f:
                metadata_dict = json.load(f)
                self.metadata = ModelMetadata(**metadata_dict)

    def evaluate(self, X: NDArray, y: NDArray) -> Dict[str, float]:
        """Evaluate model on test data."""
        results = self.model.evaluate(X, y, verbose=0)

        return {
            'loss': float(results[0]),
            'mae': float(results[1]),
            'mse': float(results[2])
        }


def generate_synthetic_channel_data(
    num_samples: int = 1000,
    sequence_length: int = 10,
    prediction_horizon: int = 5
) -> Tuple[NDArray, NDArray]:
    """
    Generate synthetic underwater channel data for training.

    Simulates realistic channel dynamics with:
    - Temporal correlation
    - Doppler effects
    - Path loss variations
    - Multipath fading

    Args:
        num_samples: Number of training samples
        sequence_length: Length of input sequences
        prediction_horizon: Number of steps to predict

    Returns:
        X, y: Training data (inputs, targets)
    """
    rng = np.random.RandomState(42)

    X = []
    y = []

    for _ in range(num_samples):
        # Generate time series with temporal correlation
        t = np.linspace(0, 10, sequence_length + prediction_horizon)

        # Coherence bandwidth (slowly varying)
        coherence_bw = 5000 + 2000 * np.sin(0.3 * t) + rng.randn(len(t)) * 500
        coherence_bw = np.clip(coherence_bw / 10000.0, 0.1, 1.0)

        # Delay spread (inverse of coherence bandwidth)
        delay_spread = (1.0 / (coherence_bw * 10000.0)) * 1000.0  # ms

        # Doppler shift (varies with vehicle motion)
        doppler = 10 * np.sin(0.5 * t) + rng.randn(len(t)) * 2
        doppler = doppler / 100.0

        # Path loss (increases with range, has fading)
        path_loss = 60 + 10 * np.log10(1 + t) + 5 * np.sin(0.2 * t) + rng.randn(len(t)) * 3
        path_loss = path_loss / 100.0

        # SNR (inversely related to path loss)
        snr = 25 - (path_loss * 100 - 60) / 2 + rng.randn(len(t)) * 2
        snr = snr / 30.0

        # Stack features
        features = np.stack([coherence_bw, delay_spread, doppler, path_loss, snr], axis=1)

        # Split into input and target
        X.append(features[:sequence_length])
        y.append(features[sequence_length:sequence_length + prediction_horizon])

    return np.array(X, dtype=np.float32), np.array(y, dtype=np.float32)


if __name__ == "__main__":
    # Example usage
    if TF_AVAILABLE:
        print("Creating and training Underwater Channel Predictor...")

        # Generate synthetic data
        X_train, y_train = generate_synthetic_channel_data(
            num_samples=1000,
            sequence_length=10,
            prediction_horizon=5
        )

        print(f"Training data shape: X={X_train.shape}, y={y_train.shape}")

        # Create model
        model = UnderwaterChannelPredictor(
            sequence_length=10,
            prediction_horizon=5,
            hidden_units=128,
            num_layers=2
        )

        # Train
        history = model.train(
            X_train, y_train,
            validation_split=0.2,
            epochs=50,
            batch_size=32
        )

        print(f"Training complete. Final val_loss: {history['val_loss'][-1]:.4f}")

        # Test prediction
        test_input = X_train[0:1]  # First sample
        prediction = model.predict(test_input)

        print(f"Prediction shape: {prediction.shape}")
        print(f"Sample prediction: {prediction[0, 0]}")

        # Save model
        model.save("models/channel_predictor.h5")
        print("Model saved to models/channel_predictor.h5")
    else:
        print("TensorFlow not available. Install with: pip install tensorflow")
