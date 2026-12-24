"""
INS Error Correction using Neural Networks

Learns to predict and correct INS drift errors based on:
- Historical IMU measurements
- Vehicle dynamics
- Environmental conditions
- Mission profile

This model enhances navigation accuracy by learning systematic
error patterns that traditional EKF may miss.
"""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
from numpy.typing import NDArray

try:
    import tensorflow as tf  # noqa: F401  (availability probe)
    from tensorflow import keras
    from tensorflow.keras import layers, models, optimizers, regularizers
    TF_AVAILABLE = True
except ImportError:
    TF_AVAILABLE = False


@dataclass
class INSErrorSample:
    """Training sample for INS error correction."""
    # Input features
    gyro_readings: NDArray  # (sequence_length, 3)
    accel_readings: NDArray  # (sequence_length, 3)
    velocity: NDArray  # (3,)
    depth: float
    mission_duration: float

    # Target (ground truth error)
    position_error: NDArray  # (3,)
    velocity_error: NDArray  # (3,)
    attitude_error: NDArray  # (3,)


class INSErrorCorrectionModel:
    """
    Neural network for predicting and correcting INS errors.

    Architecture:
    - CNN layers for processing IMU time series
    - Dense layers for mission context
    - Concatenation and final prediction layers
    - Multi-task output: position, velocity, attitude errors
    """

    def __init__(
        self,
        sequence_length: int = 100,
        learning_rate: float = 0.001
    ):
        if not TF_AVAILABLE:
            raise ImportError("TensorFlow required for this model")

        self.sequence_length = sequence_length
        self.learning_rate = learning_rate
        self.model = None
        self.is_trained = False

        self._build_model()

    def _build_model(self):
        """Build multi-input neural network."""

        # Input 1: Gyroscope time series (sequence_length, 3)
        gyro_input = layers.Input(shape=(self.sequence_length, 3), name='gyro_input')

        # Input 2: Accelerometer time series (sequence_length, 3)
        accel_input = layers.Input(shape=(self.sequence_length, 3), name='accel_input')

        # Input 3: Mission context (5 features: vx, vy, vz, depth, duration)
        context_input = layers.Input(shape=(5,), name='context_input')

        # Process gyro with 1D CNN
        gyro_features = layers.Conv1D(32, kernel_size=5, activation='relu')(gyro_input)
        gyro_features = layers.MaxPooling1D(pool_size=2)(gyro_features)
        gyro_features = layers.Conv1D(64, kernel_size=5, activation='relu')(gyro_features)
        gyro_features = layers.MaxPooling1D(pool_size=2)(gyro_features)
        gyro_features = layers.Flatten()(gyro_features)

        # Process accel with 1D CNN
        accel_features = layers.Conv1D(32, kernel_size=5, activation='relu')(accel_input)
        accel_features = layers.MaxPooling1D(pool_size=2)(accel_features)
        accel_features = layers.Conv1D(64, kernel_size=5, activation='relu')(accel_features)
        accel_features = layers.MaxPooling1D(pool_size=2)(accel_features)
        accel_features = layers.Flatten()(accel_features)

        # Process context
        context_features = layers.Dense(32, activation='relu')(context_input)
        context_features = layers.Dropout(0.2)(context_features)

        # Concatenate all features
        combined = layers.Concatenate()([gyro_features, accel_features, context_features])

        # Shared dense layers
        x = layers.Dense(256, activation='relu', kernel_regularizer=regularizers.l2(0.01))(combined)
        x = layers.Dropout(0.3)(x)
        x = layers.Dense(128, activation='relu', kernel_regularizer=regularizers.l2(0.01))(x)
        x = layers.Dropout(0.3)(x)

        # Multi-task outputs
        position_error = layers.Dense(64, activation='relu', name='pos_dense')(x)
        position_error = layers.Dense(3, name='position_error')(position_error)

        velocity_error = layers.Dense(64, activation='relu', name='vel_dense')(x)
        velocity_error = layers.Dense(3, name='velocity_error')(velocity_error)

        attitude_error = layers.Dense(64, activation='relu', name='att_dense')(x)
        attitude_error = layers.Dense(3, name='attitude_error')(attitude_error)

        # Create model
        model = models.Model(
            inputs=[gyro_input, accel_input, context_input],
            outputs=[position_error, velocity_error, attitude_error]
        )

        # Compile with multi-task losses
        model.compile(
            optimizer=optimizers.Adam(learning_rate=self.learning_rate),
            loss={
                'position_error': 'mse',
                'velocity_error': 'mse',
                'attitude_error': 'mse'
            },
            loss_weights={
                'position_error': 1.0,
                'velocity_error': 0.5,
                'attitude_error': 0.5
            },
            metrics=['mae']
        )

        self.model = model

    def preprocess_sample(self, sample: INSErrorSample) -> Tuple[Dict, Dict]:
        """
        Convert INSErrorSample to model input format.

        Args:
            sample: INS error sample

        Returns:
            inputs, targets dictionaries
        """
        # Normalize inputs
        gyro_norm = sample.gyro_readings / 10.0  # Assume ±10 rad/s range
        accel_norm = sample.accel_readings / 20.0  # Assume ±20 m/s² range

        context = np.array([
            sample.velocity[0] / 5.0,  # Normalize to ±5 m/s
            sample.velocity[1] / 5.0,
            sample.velocity[2] / 5.0,
            sample.depth / 500.0,  # Normalize to 500m max depth
            sample.mission_duration / 3600.0  # Normalize to 1 hour
        ], dtype=np.float32)

        inputs = {
            'gyro_input': gyro_norm,
            'accel_input': accel_norm,
            'context_input': context
        }

        targets = {
            'position_error': sample.position_error,
            'velocity_error': sample.velocity_error,
            'attitude_error': sample.attitude_error
        }

        return inputs, targets

    def train(
        self,
        samples: List[INSErrorSample],
        validation_split: float = 0.2,
        epochs: int = 100,
        batch_size: int = 32
    ) -> Dict[str, Any]:
        """
        Train the error correction model.

        Args:
            samples: List of training samples
            validation_split: Fraction for validation
            epochs: Number of training epochs
            batch_size: Training batch size

        Returns:
            Training history
        """
        # Convert samples to arrays
        gyro_data = []
        accel_data = []
        context_data = []
        pos_errors = []
        vel_errors = []
        att_errors = []

        for sample in samples:
            inputs, targets = self.preprocess_sample(sample)
            gyro_data.append(inputs['gyro_input'])
            accel_data.append(inputs['accel_input'])
            context_data.append(inputs['context_input'])
            pos_errors.append(targets['position_error'])
            vel_errors.append(targets['velocity_error'])
            att_errors.append(targets['attitude_error'])

        X = {
            'gyro_input': np.array(gyro_data),
            'accel_input': np.array(accel_data),
            'context_input': np.array(context_data)
        }

        y = {
            'position_error': np.array(pos_errors),
            'velocity_error': np.array(vel_errors),
            'attitude_error': np.array(att_errors)
        }

        # Callbacks
        early_stopping = keras.callbacks.EarlyStopping(
            monitor='val_loss',
            patience=15,
            restore_best_weights=True
        )

        reduce_lr = keras.callbacks.ReduceLROnPlateau(
            monitor='val_loss',
            factor=0.5,
            patience=7,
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

        return history.history

    def predict_errors(
        self,
        gyro_readings: NDArray,
        accel_readings: NDArray,
        velocity: NDArray,
        depth: float,
        mission_duration: float
    ) -> Dict[str, NDArray]:
        """
        Predict INS errors for given inputs.

        Args:
            gyro_readings: Recent gyro measurements (sequence_length, 3)
            accel_readings: Recent accel measurements (sequence_length, 3)
            velocity: Current velocity estimate (3,)
            depth: Current depth
            mission_duration: Time since mission start

        Returns:
            Predicted errors
        """
        if not self.is_trained:
            raise ValueError("Model not trained yet")

        # Create sample
        sample = INSErrorSample(
            gyro_readings=gyro_readings,
            accel_readings=accel_readings,
            velocity=velocity,
            depth=depth,
            mission_duration=mission_duration,
            position_error=np.zeros(3),
            velocity_error=np.zeros(3),
            attitude_error=np.zeros(3)
        )

        inputs, _ = self.preprocess_sample(sample)

        # Add batch dimension
        X = {
            'gyro_input': np.expand_dims(inputs['gyro_input'], 0),
            'accel_input': np.expand_dims(inputs['accel_input'], 0),
            'context_input': np.expand_dims(inputs['context_input'], 0)
        }

        predictions = self.model.predict(X, verbose=0)

        return {
            'position_error': predictions[0][0],
            'velocity_error': predictions[1][0],
            'attitude_error': predictions[2][0]
        }

    def correct_ins_estimate(
        self,
        ins_position: NDArray,
        ins_velocity: NDArray,
        ins_attitude: NDArray,
        gyro_readings: NDArray,
        accel_readings: NDArray,
        depth: float,
        mission_duration: float
    ) -> Dict[str, NDArray]:
        """
        Apply ML-based correction to INS estimates.

        Args:
            ins_position: Current INS position estimate
            ins_velocity: Current INS velocity estimate
            ins_attitude: Current INS attitude estimate (Euler angles)
            gyro_readings: Recent gyro history
            accel_readings: Recent accel history
            depth: Current depth
            mission_duration: Mission time

        Returns:
            Corrected estimates
        """
        # Predict errors
        errors = self.predict_errors(
            gyro_readings,
            accel_readings,
            ins_velocity,
            depth,
            mission_duration
        )

        # Apply corrections
        corrected_position = ins_position - errors['position_error']
        corrected_velocity = ins_velocity - errors['velocity_error']
        corrected_attitude = ins_attitude - errors['attitude_error']

        return {
            'position': corrected_position,
            'velocity': corrected_velocity,
            'attitude': corrected_attitude,
            'predicted_errors': errors,
            'confidence': 0.8  # Could be computed from uncertainty
        }

    def save(self, filepath: str):
        """Save model to disk."""
        self.model.save(filepath)

        # Save hyperparameters
        config_path = Path(filepath).parent / f"{Path(filepath).stem}_config.json"
        config = {
            'sequence_length': self.sequence_length,
            'learning_rate': self.learning_rate
        }
        with open(config_path, 'w') as f:
            json.dump(config, f, indent=2)

    def load(self, filepath: str):
        """Load model from disk."""
        self.model = keras.models.load_model(filepath)
        self.is_trained = True

        # Load hyperparameters
        config_path = Path(filepath).parent / f"{Path(filepath).stem}_config.json"
        if config_path.exists():
            with open(config_path, 'r') as f:
                config = json.load(f)
                self.sequence_length = config['sequence_length']
                self.learning_rate = config['learning_rate']


def generate_synthetic_ins_training_data(
    num_samples: int = 500,
    sequence_length: int = 100
) -> List[INSErrorSample]:
    """
    Generate synthetic INS error training data.

    Simulates realistic error patterns:
    - Bias drift over time
    - Random walk
    - Temperature-dependent drift
    - Vibration-induced errors

    Args:
        num_samples: Number of training samples
        sequence_length: Length of IMU sequences

    Returns:
        List of training samples
    """
    rng = np.random.RandomState(42)
    samples = []

    for _ in range(num_samples):
        # Simulate mission parameters
        mission_duration = rng.uniform(60, 3600)  # 1 min to 1 hour
        depth = rng.uniform(-10, -500)  # 10m to 500m depth

        velocity = rng.randn(3) * 2.0  # ±2 m/s typical

        # Generate IMU time series
        dt = mission_duration / sequence_length
        t = np.arange(sequence_length) * dt

        # Gyro with bias drift
        gyro_bias = rng.randn(3) * 0.01  # Initial bias
        gyro_drift_rate = rng.randn(3) * 0.0001  # Drift rate
        gyro_readings = np.zeros((sequence_length, 3))

        for i in range(sequence_length):
            # Bias + random walk + noise
            current_bias = gyro_bias + gyro_drift_rate * t[i]
            gyro_readings[i] = current_bias + rng.randn(3) * 0.01

        # Accelerometer with similar pattern
        accel_bias = rng.randn(3) * 0.001
        accel_drift_rate = rng.randn(3) * 0.00001
        accel_readings = np.zeros((sequence_length, 3))

        for i in range(sequence_length):
            current_bias = accel_bias + accel_drift_rate * t[i]
            accel_readings[i] = current_bias + rng.randn(3) * 0.001

        # Compute resulting position error (simplified)
        # Error grows quadratically with time due to double integration
        position_error = (
            gyro_bias * mission_duration**2 / 2 +
            accel_bias * mission_duration**2 / 2 +
            rng.randn(3) * 5.0  # Additional random error
        )

        # Velocity error grows linearly
        velocity_error = (
            accel_bias * mission_duration +
            rng.randn(3) * 0.5
        )

        # Attitude error from gyro drift
        attitude_error = (
            gyro_bias * mission_duration +
            rng.randn(3) * 0.1
        )

        sample = INSErrorSample(
            gyro_readings=gyro_readings.astype(np.float32),
            accel_readings=accel_readings.astype(np.float32),
            velocity=velocity.astype(np.float32),
            depth=float(depth),
            mission_duration=float(mission_duration),
            position_error=position_error.astype(np.float32),
            velocity_error=velocity_error.astype(np.float32),
            attitude_error=attitude_error.astype(np.float32)
        )

        samples.append(sample)

    return samples


if __name__ == "__main__":
    if TF_AVAILABLE:
        print("Creating and training INS Error Correction Model...")

        # Generate synthetic training data
        training_samples = generate_synthetic_ins_training_data(
            num_samples=500,
            sequence_length=100
        )

        print(f"Generated {len(training_samples)} training samples")

        # Create model
        model = INSErrorCorrectionModel(sequence_length=100)

        # Train
        history = model.train(
            training_samples,
            validation_split=0.2,
            epochs=50,
            batch_size=16
        )

        print("Training complete")
        print(f"Final val_position_error_loss: {history['val_position_error_loss'][-1]:.4f}")

        # Test prediction
        test_sample = training_samples[0]
        predicted_errors = model.predict_errors(
            test_sample.gyro_readings,
            test_sample.accel_readings,
            test_sample.velocity,
            test_sample.depth,
            test_sample.mission_duration
        )

        print("\nTest prediction:")
        print(f"Predicted position error: {predicted_errors['position_error']}")
        print(f"True position error: {test_sample.position_error}")

        # Save model
        model.save("models/ins_error_correction.h5")
        print("\nModel saved to models/ins_error_correction.h5")
    else:
        print("TensorFlow not available. Install with: pip install tensorflow")
