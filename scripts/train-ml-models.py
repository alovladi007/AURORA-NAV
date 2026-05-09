#!/usr/bin/env python3
"""
ML Model Training Script for AURORA-NAV
Trains all three ML models with synthetic training data
"""
import os
import sys
import numpy as np
from pathlib import Path

# Add backend to path
backend_dir = Path(__file__).parent.parent / "backend"
sys.path.insert(0, str(backend_dir))

print("="*50)
print("AURORA-NAV ML Model Training")
print("="*50)
print()

# Check TensorFlow availability
try:
    import tensorflow as tf
    print(f"✓ TensorFlow {tf.__version__} loaded")
except ImportError:
    print("✗ TensorFlow not installed")
    print("Install with: pip install tensorflow>=2.13.0")
    sys.exit(1)

from app.ml.channel_predictor import create_channel_predictor_model
from app.ml.ins_corrector import create_ins_corrector_model
from app.ml.anomaly_detector import create_anomaly_detector_model

# Configuration
MODELS_DIR = Path("./models")
EPOCHS_CHANNEL = 50
EPOCHS_INS = 100
EPOCHS_ANOMALY = 50
BATCH_SIZE = 32


def generate_channel_training_data(n_samples=10000):
    """Generate synthetic underwater channel training data"""
    print("Generating channel predictor training data...")

    # Input: [frequency, range, depth, temperature, salinity]
    # Output: [path_loss, delay_spread]

    X = []
    y = []

    for _ in range(n_samples):
        freq = np.random.uniform(10, 50)  # kHz
        range_m = np.random.uniform(100, 5000)  # meters
        depth = np.random.uniform(10, 1000)  # meters
        temp = np.random.uniform(5, 25)  # Celsius
        salinity = np.random.uniform(30, 40)  # PSU

        # Simplified Thorp model for path loss
        f_khz = freq
        alpha = (0.11 * f_khz**2) / (1 + f_khz**2) + 44 * f_khz**2 / (4100 + f_khz**2) + 2.75e-4 * f_khz**2 + 0.003
        TL = 20 * np.log10(range_m) + alpha * range_m / 1000

        # Delay spread based on multipath
        delay_spread = 0.001 + 0.0001 * np.sqrt(range_m)

        X.append([freq, range_m, depth, temp, salinity])
        y.append([TL, delay_spread])

    return np.array(X, dtype=np.float32), np.array(y, dtype=np.float32)


def generate_ins_training_data(n_samples=10000):
    """Generate synthetic INS error correction training data"""
    print("Generating INS corrector training data...")

    # Input: IMU readings over time window
    # Output: position error correction

    X = []
    y = []

    for _ in range(n_samples):
        # Simulate 10 IMU readings
        imu_sequence = []
        true_error = np.random.randn(3) * 10  # True position error

        for t in range(10):
            acc = np.random.randn(3) * 0.01 + true_error * 0.001
            gyro = np.random.randn(3) * 0.001
            imu_sequence.append(np.concatenate([acc, gyro]))

        X.append(imu_sequence)
        y.append(true_error)

    return np.array(X, dtype=np.float32), np.array(y, dtype=np.float32)


def generate_anomaly_training_data(n_samples=10000):
    """Generate synthetic sensor anomaly detection training data"""
    print("Generating anomaly detector training data...")

    # Input: sensor readings
    # Output: reconstructed sensor readings (autoencoder)

    X = []

    for _ in range(n_samples):
        # Normal sensor readings
        normal_data = {
            'acceleration': np.random.randn(3) * 0.1,
            'angular_velocity': np.random.randn(3) * 0.05,
            'depth': np.random.uniform(10, 500),
            'temperature': np.random.uniform(5, 25),
        }

        sensor_vector = np.concatenate([
            normal_data['acceleration'],
            normal_data['angular_velocity'],
            [normal_data['depth'], normal_data['temperature']]
        ])

        X.append(sensor_vector)

    X = np.array(X, dtype=np.float32)
    return X, X  # Autoencoder trains to reconstruct input


def train_channel_predictor():
    """Train underwater channel predictor model"""
    print("\n" + "="*50)
    print("Training Channel Predictor (LSTM)")
    print("="*50)

    # Generate data
    X_train, y_train = generate_channel_training_data(10000)
    X_val, y_val = generate_channel_training_data(2000)

    print(f"Training samples: {len(X_train)}")
    print(f"Validation samples: {len(X_val)}")

    # Reshape for LSTM (add sequence dimension)
    X_train = X_train.reshape(-1, 1, 5)
    X_val = X_val.reshape(-1, 1, 5)

    # Create and train model
    model = create_channel_predictor_model()

    history = model.fit(
        X_train, y_train,
        validation_data=(X_val, y_val),
        epochs=EPOCHS_CHANNEL,
        batch_size=BATCH_SIZE,
        verbose=1
    )

    # Save model
    model_path = MODELS_DIR / "underwater_channel_predictor.h5"
    model.save(model_path)
    print(f"\n✓ Model saved: {model_path}")

    # Evaluate
    val_loss = history.history['val_loss'][-1]
    print(f"✓ Final validation loss: {val_loss:.4f}")

    return model


def train_ins_corrector():
    """Train INS error corrector model"""
    print("\n" + "="*50)
    print("Training INS Error Corrector (CNN)")
    print("="*50)

    # Generate data
    X_train, y_train = generate_ins_training_data(10000)
    X_val, y_val = generate_ins_training_data(2000)

    print(f"Training samples: {len(X_train)}")
    print(f"Validation samples: {len(X_val)}")

    # Create and train model
    model = create_ins_corrector_model()

    history = model.fit(
        X_train, y_train,
        validation_data=(X_val, y_val),
        epochs=EPOCHS_INS,
        batch_size=BATCH_SIZE,
        verbose=1
    )

    # Save model
    model_path = MODELS_DIR / "ins_error_corrector.h5"
    model.save(model_path)
    print(f"\n✓ Model saved: {model_path}")

    # Evaluate
    val_loss = history.history['val_loss'][-1]
    print(f"✓ Final validation loss: {val_loss:.4f}")

    return model


def train_anomaly_detector():
    """Train sensor anomaly detector model"""
    print("\n" + "="*50)
    print("Training Anomaly Detector (Autoencoder)")
    print("="*50)

    # Generate data
    X_train, _ = generate_anomaly_training_data(10000)
    X_val, _ = generate_anomaly_training_data(2000)

    print(f"Training samples: {len(X_train)}")
    print(f"Validation samples: {len(X_val)}")

    # Create and train model
    model = create_anomaly_detector_model()

    history = model.fit(
        X_train, X_train,  # Autoencoder reconstructs input
        validation_data=(X_val, X_val),
        epochs=EPOCHS_ANOMALY,
        batch_size=BATCH_SIZE,
        verbose=1
    )

    # Save model
    model_path = MODELS_DIR / "sensor_anomaly_detector.h5"
    model.save(model_path)
    print(f"\n✓ Model saved: {model_path}")

    # Evaluate
    val_loss = history.history['val_loss'][-1]
    print(f"✓ Final validation loss: {val_loss:.4f}")

    return model


def main():
    """Main training pipeline"""
    # Create models directory
    MODELS_DIR.mkdir(exist_ok=True)

    print(f"Models will be saved to: {MODELS_DIR.absolute()}")
    print()

    try:
        # Train all models
        train_channel_predictor()
        train_ins_corrector()
        train_anomaly_detector()

        print("\n" + "="*50)
        print("✓ All models trained successfully!")
        print("="*50)
        print()
        print("Trained models:")
        for model_file in MODELS_DIR.glob("*.h5"):
            size_mb = model_file.stat().st_size / (1024 * 1024)
            print(f"  - {model_file.name} ({size_mb:.2f} MB)")

        print()
        print("To use the models:")
        print("  1. Copy models to backend/models/ directory")
        print("  2. Set ML_MODELS_ENABLED=true in .env")
        print("  3. Restart backend: uvicorn app.main:app --reload")

    except Exception as e:
        print(f"\n✗ Training failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
