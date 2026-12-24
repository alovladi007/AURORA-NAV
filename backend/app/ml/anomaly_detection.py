"""
Sensor Anomaly Detection using Autoencoders

Detects anomalous sensor readings that may indicate:
- Sensor malfunction or failure
- Environmental anomalies
- Data corruption
- Cyber attacks

Uses reconstruction error from autoencoder as anomaly score.
"""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from numpy.typing import NDArray

try:
    import tensorflow as tf  # noqa: F401  (availability probe)
    from tensorflow import keras
    from tensorflow.keras import layers, models, optimizers
    TF_AVAILABLE = True
except ImportError:
    TF_AVAILABLE = False


@dataclass
class SensorReading:
    """Multi-sensor reading at a single time step."""
    timestamp: float

    # IMU
    gyro: NDArray  # (3,) rad/s
    accel: NDArray  # (3,) m/s²

    # DVL
    dvl_velocity: NDArray  # (3,) m/s
    dvl_altitude: float  # m
    dvl_bottom_lock: bool

    # Pressure/Depth
    depth: float  # m
    pressure: float  # bar

    # LBL/USBL (if available)
    acoustic_ranges: Optional[List[float]] = None  # m

    # Status flags
    is_anomaly: bool = False


class SensorAnomalyDetector:
    """
    Autoencoder-based anomaly detection for multi-sensor data.

    Architecture:
    - Encoder: Compresses sensor readings to latent representation
    - Decoder: Reconstructs original readings
    - Anomaly score: Reconstruction error (MSE)
    - Threshold: Determined from training data distribution
    """

    def __init__(
        self,
        latent_dim: int = 16,
        learning_rate: float = 0.001
    ):
        if not TF_AVAILABLE:
            raise ImportError("TensorFlow required for this model")

        self.latent_dim = latent_dim
        self.learning_rate = learning_rate
        self.model = None
        self.encoder = None
        self.decoder = None
        self.threshold = None
        self.is_trained = False

        # Feature dimensions
        self.input_dim = 17  # Total sensor features

        self._build_model()

    def _build_model(self):
        """Build autoencoder architecture."""

        # Input: All sensor readings as flat vector
        input_layer = layers.Input(shape=(self.input_dim,), name='sensor_input')

        # Encoder
        encoded = layers.Dense(64, activation='relu')(input_layer)
        encoded = layers.BatchNormalization()(encoded)
        encoded = layers.Dropout(0.2)(encoded)

        encoded = layers.Dense(32, activation='relu')(encoded)
        encoded = layers.BatchNormalization()(encoded)
        encoded = layers.Dropout(0.2)(encoded)

        # Latent representation
        latent = layers.Dense(self.latent_dim, activation='relu', name='latent')(encoded)

        # Decoder
        decoded = layers.Dense(32, activation='relu')(latent)
        decoded = layers.BatchNormalization()(decoded)
        decoded = layers.Dropout(0.2)(decoded)

        decoded = layers.Dense(64, activation='relu')(decoded)
        decoded = layers.BatchNormalization()(decoded)
        decoded = layers.Dropout(0.2)(decoded)

        # Output reconstruction
        output_layer = layers.Dense(self.input_dim, name='reconstruction')(decoded)

        # Full autoencoder
        autoencoder = models.Model(inputs=input_layer, outputs=output_layer)

        autoencoder.compile(
            optimizer=optimizers.Adam(learning_rate=self.learning_rate),
            loss='mse',
            metrics=['mae']
        )

        # Also create separate encoder and decoder for analysis
        self.encoder = models.Model(inputs=input_layer, outputs=latent)

        latent_input = layers.Input(shape=(self.latent_dim,))
        decoder_layer = autoencoder.layers[-5](latent_input)  # First decoder dense
        for layer in autoencoder.layers[-4:]:  # Rest of decoder
            decoder_layer = layer(decoder_layer)
        self.decoder = models.Model(inputs=latent_input, outputs=decoder_layer)

        self.model = autoencoder

    def preprocess_sensor_reading(self, reading: SensorReading) -> NDArray:
        """
        Convert sensor reading to feature vector.

        Args:
            reading: Sensor reading

        Returns:
            Feature vector (17,)
        """
        features = []

        # Gyro (3)
        features.extend(reading.gyro / 10.0)  # Normalize to ±10 rad/s

        # Accel (3)
        features.extend(reading.accel / 20.0)  # Normalize to ±20 m/s²

        # DVL velocity (3)
        features.extend(reading.dvl_velocity / 5.0)  # Normalize to ±5 m/s

        # DVL altitude (1)
        features.append(reading.dvl_altitude / 200.0)  # Normalize to 200m

        # DVL bottom lock (1)
        features.append(1.0 if reading.dvl_bottom_lock else 0.0)

        # Depth (1)
        features.append(reading.depth / 500.0)  # Normalize to 500m

        # Pressure (1)
        features.append(reading.pressure / 50.0)  # Normalize to 50 bar

        # Acoustic ranges (4) - use first 4 or pad with zeros
        if reading.acoustic_ranges:
            ranges = reading.acoustic_ranges[:4]
            ranges.extend([0.0] * (4 - len(ranges)))  # Pad if needed
            features.extend([r / 5000.0 for r in ranges])  # Normalize to 5km
        else:
            features.extend([0.0] * 4)

        return np.array(features, dtype=np.float32)

    def train(
        self,
        normal_readings: List[SensorReading],
        validation_split: float = 0.2,
        epochs: int = 100,
        batch_size: int = 32
    ) -> Dict[str, Any]:
        """
        Train autoencoder on normal sensor data.

        Args:
            normal_readings: List of normal (non-anomalous) sensor readings
            validation_split: Fraction for validation
            epochs: Number of training epochs
            batch_size: Training batch size

        Returns:
            Training history
        """
        # Convert readings to feature vectors
        X = np.array([
            self.preprocess_sensor_reading(reading)
            for reading in normal_readings
        ])

        # Callbacks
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
            X, X,  # Autoencoder: X -> X
            validation_split=validation_split,
            epochs=epochs,
            batch_size=batch_size,
            callbacks=[early_stopping, reduce_lr],
            verbose=1
        )

        # Compute threshold from training data
        self._compute_threshold(X)

        self.is_trained = True

        return history.history

    def _compute_threshold(self, X: NDArray, percentile: float = 95.0):
        """
        Compute anomaly threshold from reconstruction errors on normal data.

        Args:
            X: Normal training data
            percentile: Percentile for threshold (e.g., 95 = top 5% are anomalies)
        """
        # Get reconstruction errors
        reconstructions = self.model.predict(X, verbose=0)
        errors = np.mean((X - reconstructions) ** 2, axis=1)

        # Set threshold at percentile
        self.threshold = np.percentile(errors, percentile)

        print(f"Anomaly threshold set to: {self.threshold:.6f}")

    def compute_reconstruction_error(self, reading: SensorReading) -> float:
        """
        Compute reconstruction error for a single reading.

        Args:
            reading: Sensor reading

        Returns:
            Reconstruction error (MSE)
        """
        if not self.is_trained:
            raise ValueError("Model not trained yet")

        X = self.preprocess_sensor_reading(reading)
        X = np.expand_dims(X, axis=0)  # Add batch dimension

        reconstruction = self.model.predict(X, verbose=0)

        error = np.mean((X - reconstruction) ** 2)

        return float(error)

    def is_anomaly(self, reading: SensorReading) -> Tuple[bool, float]:
        """
        Detect if reading is anomalous.

        Args:
            reading: Sensor reading to check

        Returns:
            (is_anomaly, anomaly_score)
        """
        if not self.is_trained or self.threshold is None:
            raise ValueError("Model not trained or threshold not set")

        error = self.compute_reconstruction_error(reading)

        is_anomalous = error > self.threshold

        # Anomaly score: how many times threshold is exceeded
        anomaly_score = error / self.threshold

        return is_anomalous, anomaly_score

    def detect_batch_anomalies(
        self,
        readings: List[SensorReading]
    ) -> List[Dict[str, Any]]:
        """
        Detect anomalies in a batch of readings.

        Args:
            readings: List of sensor readings

        Returns:
            List of detection results
        """
        results = []

        for i, reading in enumerate(readings):
            is_anomalous, score = self.is_anomaly(reading)

            results.append({
                'index': i,
                'timestamp': reading.timestamp,
                'is_anomaly': is_anomalous,
                'anomaly_score': float(score),
                'reconstruction_error': float(score * self.threshold)
            })

        return results

    def get_latent_representation(self, reading: SensorReading) -> NDArray:
        """
        Get latent space representation of sensor reading.

        Useful for visualization and clustering.

        Args:
            reading: Sensor reading

        Returns:
            Latent vector
        """
        if not self.is_trained:
            raise ValueError("Model not trained yet")

        X = self.preprocess_sensor_reading(reading)
        X = np.expand_dims(X, axis=0)

        latent = self.encoder.predict(X, verbose=0)

        return latent[0]

    def save(self, filepath: str):
        """Save model to disk."""
        self.model.save(filepath)

        # Save threshold and config
        config_path = Path(filepath).parent / f"{Path(filepath).stem}_config.json"
        config = {
            'latent_dim': self.latent_dim,
            'learning_rate': self.learning_rate,
            'threshold': float(self.threshold) if self.threshold else None
        }
        with open(config_path, 'w') as f:
            json.dump(config, f, indent=2)

    def load(self, filepath: str):
        """Load model from disk."""
        self.model = keras.models.load_model(filepath)
        self.is_trained = True

        # Rebuild encoder and decoder
        # ... (would need to recreate from saved model)

        # Load threshold and config
        config_path = Path(filepath).parent / f"{Path(filepath).stem}_config.json"
        if config_path.exists():
            with open(config_path, 'r') as f:
                config = json.load(f)
                self.latent_dim = config['latent_dim']
                self.learning_rate = config['learning_rate']
                self.threshold = config['threshold']


def generate_synthetic_sensor_data(
    num_normal: int = 1000,
    num_anomalous: int = 100
) -> Tuple[List[SensorReading], List[SensorReading]]:
    """
    Generate synthetic sensor data for training and testing.

    Args:
        num_normal: Number of normal readings
        num_anomalous: Number of anomalous readings

    Returns:
        normal_readings, anomalous_readings
    """
    rng = np.random.RandomState(42)

    normal_readings = []
    anomalous_readings = []

    # Generate normal readings
    for i in range(num_normal):
        reading = SensorReading(
            timestamp=float(i),
            gyro=rng.randn(3) * 0.1,  # Normal gyro noise
            accel=rng.randn(3) * 0.05,  # Normal accel noise
            dvl_velocity=np.array([2.0, 0.5, 0.0]) + rng.randn(3) * 0.1,
            dvl_altitude=50.0 + rng.randn() * 5.0,
            dvl_bottom_lock=True,
            depth=-50.0 + rng.randn() * 2.0,
            pressure=5.0 + rng.randn() * 0.1,
            acoustic_ranges=[
                1000.0 + rng.randn() * 10.0,
                1200.0 + rng.randn() * 10.0,
                900.0 + rng.randn() * 10.0,
                1100.0 + rng.randn() * 10.0
            ],
            is_anomaly=False
        )
        normal_readings.append(reading)

    # Generate anomalous readings
    for i in range(num_anomalous):
        anomaly_type = rng.choice([
            'gyro_failure',
            'dvl_failure',
            'pressure_spike',
            'acoustic_outlier'
        ])

        if anomaly_type == 'gyro_failure':
            # Gyro stuck or saturated
            gyro = np.array([10.0, 0.0, 0.0])  # Saturated
        elif anomaly_type == 'dvl_failure':
            # DVL reports zero velocity or loses bottom lock
            dvl_velocity = np.zeros(3)
            dvl_bottom_lock = False
        elif anomaly_type == 'pressure_spike':
            # Sudden pressure change
            depth = -200.0  # Sudden depth change
            pressure = 20.0  # Corresponding pressure
        else:  # acoustic_outlier
            # Acoustic range outlier
            acoustic_ranges = [5000.0, 100.0, 4500.0, 200.0]  # Inconsistent

        # Default values
        gyro = gyro if anomaly_type == 'gyro_failure' else rng.randn(3) * 0.1
        dvl_velocity = dvl_velocity if anomaly_type == 'dvl_failure' else np.array([2.0, 0.5, 0.0]) + rng.randn(3) * 0.1
        dvl_bottom_lock = dvl_bottom_lock if anomaly_type == 'dvl_failure' else True
        depth = depth if anomaly_type == 'pressure_spike' else -50.0 + rng.randn() * 2.0
        pressure = pressure if anomaly_type == 'pressure_spike' else 5.0 + rng.randn() * 0.1
        acoustic_ranges = acoustic_ranges if anomaly_type == 'acoustic_outlier' else [
            1000.0 + rng.randn() * 10.0,
            1200.0 + rng.randn() * 10.0,
            900.0 + rng.randn() * 10.0,
            1100.0 + rng.randn() * 10.0
        ]

        reading = SensorReading(
            timestamp=float(num_normal + i),
            gyro=gyro,
            accel=rng.randn(3) * 0.05,
            dvl_velocity=dvl_velocity,
            dvl_altitude=50.0 + rng.randn() * 5.0,
            dvl_bottom_lock=dvl_bottom_lock,
            depth=depth,
            pressure=pressure,
            acoustic_ranges=acoustic_ranges,
            is_anomaly=True
        )
        anomalous_readings.append(reading)

    return normal_readings, anomalous_readings


if __name__ == "__main__":
    if TF_AVAILABLE:
        print("Creating and training Sensor Anomaly Detector...")

        # Generate synthetic data
        normal_readings, anomalous_readings = generate_synthetic_sensor_data(
            num_normal=1000,
            num_anomalous=100
        )

        print(f"Generated {len(normal_readings)} normal and {len(anomalous_readings)} anomalous readings")

        # Create detector
        detector = SensorAnomalyDetector(latent_dim=16)

        # Train on normal data only
        history = detector.train(
            normal_readings,
            validation_split=0.2,
            epochs=50,
            batch_size=32
        )

        print("\nTraining complete")
        print(f"Final val_loss: {history['val_loss'][-1]:.6f}")

        # Test on mixed data
        test_readings = normal_readings[-100:] + anomalous_readings[:50]
        results = detector.detect_batch_anomalies(test_readings)

        # Compute accuracy
        true_positives = sum(1 for r in results if r['is_anomaly'] and test_readings[r['index']].is_anomaly)
        false_positives = sum(1 for r in results if r['is_anomaly'] and not test_readings[r['index']].is_anomaly)
        true_negatives = sum(1 for r in results if not r['is_anomaly'] and not test_readings[r['index']].is_anomaly)
        false_negatives = sum(1 for r in results if not r['is_anomaly'] and test_readings[r['index']].is_anomaly)

        accuracy = (true_positives + true_negatives) / len(results)
        precision = true_positives / (true_positives + false_positives) if (true_positives + false_positives) > 0 else 0
        recall = true_positives / (true_positives + false_negatives) if (true_positives + false_negatives) > 0 else 0

        print("\nTest Results:")
        print(f"Accuracy: {accuracy:.2%}")
        print(f"Precision: {precision:.2%}")
        print(f"Recall: {recall:.2%}")

        # Save model
        detector.save("models/anomaly_detector.h5")
        print("\nModel saved to models/anomaly_detector.h5")
    else:
        print("TensorFlow not available. Install with: pip install tensorflow")
