"""Small, deterministic API experiments. No radio, modem or network is connected."""

import math

import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import communications as comms

ROOT = "/api/v1/communications"


@pytest.fixture(scope="module")
def client():
    app = FastAPI()
    app.include_router(comms.router, prefix=ROOT)
    with TestClient(app) as http:
        yield http


def post(client, path, **body):
    response = client.post(ROOT + path, json=body)
    assert response.status_code == 200, response.text[:300]
    return response.json()


def test_ofdm_plots_and_errors_come_from_the_same_frame(client):
    settings = dict(fft_size=64, cp_length=16, num_symbols=5, snr_db=50, doppler_hz=0, seed=0)
    run = post(client, "/ofdm/simulate", **settings)
    assert run == post(client, "/ofdm/simulate", **settings)
    params = run["ofdm_params"]
    info = client.get(ROOT + "/ofdm/info", params={"fft_size": 64, "cp_length": 16}).json()
    assert params == {**info, "num_symbols": 5}
    assert params["num_data_subcarriers"] < params["fft_size"]
    assert run["total_bits"] == 5 * info["num_data_carrying"] * 2
    assert run["ber"] == run["bit_errors"] == 0
    assert run["snr_source"] == "configured"
    assert run["measured_snr_db"] == pytest.approx(50, abs=1)
    assert run["data_rate_bps"] == pytest.approx(info["num_data_carrying"] * 2 * 48000 / 80)
    wave = run["waveform"]
    symbol = np.array(wave["real"]) + 1j * np.array(wave["imag"])
    assert len(symbol) == 80
    np.testing.assert_allclose(symbol[:16], symbol[-16:])
    power = abs(symbol) ** 2
    assert run["papr_db"][0] == pytest.approx(10 * np.log10(power.max() / power.mean()))
    assert len(run["papr_db"]) == len(run["pilot_gain"]) == 5
    transmitted = np.fft.fftshift(np.fft.fft(symbol[16:]))
    points = run["constellation"]
    indices = np.array(points["bins"][: info["num_data_carrying"]]) + 32
    equalized = np.array(points["real"]) + 1j * np.array(points["imag"])
    np.testing.assert_allclose(equalized[: len(indices)], transmitted[indices], atol=0.02)
    assert len(run["spectrum"]["frequency_hz"]) == len(run["spectrum"]["relative_power_db"]) == 64
    assert max(run["spectrum"]["relative_power_db"]) == 0
    noisy = post(client, "/ofdm/simulate", **{**settings, "snr_db": 0})
    assert noisy["waveform"] == wave
    assert noisy["bit_errors"] > 0
    assert noisy["ber"] == noisy["bit_errors"] / noisy["total_bits"]
    shifted = post(client, "/ofdm/simulate", **{**settings, "doppler_hz": 80})
    assert shifted["constellation"] != points
    assert shifted["waveform"] == wave


def test_ofdm_aliases_padding_and_budget_mode(client):
    args = dict(num_subcarriers=32, cyclic_prefix_length=4, num_bits=123, modulation="16qam")
    result = post(client, "/ofdm/simulate", **args)
    assert result["total_bits"] == 123
    assert len(result["constellation"]["bins"]) == 31
    assert result["ofdm_params"]["fft_size"] == 32
    assert result["ofdm_params"]["cp_length"] == 4
    assert result["snr_source"] == "link_budget"
    far = post(client, "/ofdm/simulate", range_m=3000, **args)
    assert far["snr_db"] < result["snr_db"]
    assert far["transmission_loss_db"] > result["transmission_loss_db"]


def test_hamming_and_repetition_correct_each_single_bit_flip():
    words = np.array([[int(bit) for bit in f"{i:04b}"] for i in range(16)], dtype=np.uint8)
    for scheme, width in (("hamming", 7), ("repetition", 3)):
        encoded = comms._encode(words.ravel(), scheme).reshape(-1, width)
        for index in range(width):
            corrupted = encoded.copy()
            corrupted[:, index] ^= 1
            np.testing.assert_array_equal(comms._decode(corrupted.ravel(), scheme), words.ravel())


def test_fec_preserves_zero_errors_and_uses_selected_code_lengths(client):
    schemes = client.get(ROOT + "/coding/schemes").json()["schemes"]
    assert set(schemes) == {"hamming", "repetition", "none", "conv"}
    results = post(
        client,
        "/coding/compare-ber",
        fec_types=list(schemes),
        num_bits=13,
        flip_probability=0,
        seed=0,
    )["results"]
    for scheme, count in {"hamming": 28, "repetition": 39, "none": 13, "conv": 26}.items():
        entry = results[scheme]
        assert entry["encoded_bits"] == count
        assert entry["code_rate"] == pytest.approx(13 / count)
        assert entry["channel_errors"] == entry["decoded_errors"] == [0]
        assert entry["uncoded_ber"] == entry["coded_ber"] == [0]
        assert entry["coding_gain_db"] is None


def test_fec_matches_transmitted_and_decoded_error_counts(client):
    request = dict(
        fec_types=["none", "hamming", "repetition"], num_bits=91, seed=5, flip_probability=0.23
    )
    run = post(client, "/coding/compare-ber", **request)
    assert run["channel"] == "binary_symmetric"
    assert run == post(client, "/coding/compare-ber", **request)
    rng = np.random.default_rng(5)
    payload = rng.integers(0, 2, 91, dtype=np.uint8)
    mask = rng.random(273) < 0.23
    for key, result in run["results"].items():
        assert result["channel_errors"] == [int(mask[: result["encoded_bits"]].sum())]
        assert result["uncoded_ber"] == [mask[: len(payload)].mean()]
        assert result["coded_ber"] == [result["decoded_errors"][0] / len(payload)]
    assert run["results"]["repetition"]["decoded_errors"] == [
        int((mask.reshape(-1, 3).sum(axis=1) > 1).sum())
    ]


def test_snr_sweep_keeps_true_zero_and_has_no_invented_coding_gain(client):
    result = post(
        client,
        "/coding/compare-ber",
        fec_types=["none", "hamming"],
        num_bits=80,
        snr_min_db=0,
        snr_max_db=60,
        num_points=3,
    )
    assert result["channel"] == "bpsk_awgn"
    for row in result["results"].values():
        assert row["snr_db"] == [0, 30, 60]
        assert row["coded_ber"][-1] == 0
        assert row["coding_gain_db"] is None


def test_spectrum_uses_two_sided_ordered_bins_and_counts_true_occupancy(client):
    inputs = dict(
        signal_type="tone",
        sample_rate_hz=48000,
        fft_size=512,
        carrier_freq_hz=9000,
        duration_s=0.25,
        snr_db=20,
        detection_threshold_db=10,
    )
    report = post(client, "/spectrum/sense", **inputs)
    assert report["summary"]["samples"] == 12000
    energy = report["energy_detection"]
    frequencies = np.array(energy["frequencies_hz"])
    power = np.array(energy["power_spectrum_db"])
    assert len(power) == len(frequencies) == 512
    np.testing.assert_allclose(np.diff(frequencies), 48000 / 512)
    assert energy["peak_bin_hz"] == frequencies[power.argmax()] == 9000
    assert energy["threshold_db"] == pytest.approx(np.percentile(power, 10) + 10)
    mask = power > energy["threshold_db"]
    assert energy["occupancy_pct"] == pytest.approx(100 * mask.mean())
    assert energy["occupied_bins"] == mask.sum() > energy["num_occupied_bands"]
    intervals = np.zeros_like(mask)
    for lo, hi in energy["detected_bands"]:
        assert lo <= hi
        intervals |= (frequencies >= lo) & (frequencies <= hi)
    np.testing.assert_array_equal(intervals, mask)
    # Welch estimates should integrate to about the unit average sample power.
    assert (10 ** (power / 10)).sum() * energy["bin_width_hz"] == pytest.approx(1, abs=0.03)
    moved = post(client, "/spectrum/sense", **{**inputs, "carrier_freq_hz": 3000})
    assert moved["energy_detection"]["peak_bin_hz"] == 3000
    noise = post(client, "/spectrum/sense", signal_type="noise", detection_threshold_db=50)
    assert noise["energy_detection"]["occupied_bins"] == 0


def test_qpsk_spectrum_threshold_only_changes_the_classification(client):
    params = dict(
        signal_type="qpsk", sample_rate_hz=48000.0, duration_s=0.25, carrier_freq_hz=12000
    )
    low = post(client, "/spectrum/sense", detection_threshold_db=3, **params)["energy_detection"]
    high = post(client, "/spectrum/sense", detection_threshold_db=40, **params)["energy_detection"]
    assert high["occupied_bins"] < low["occupied_bins"]
    assert high["power_spectrum_db"] == low["power_spectrum_db"]
    assert high["threshold_db"] - low["threshold_db"] == pytest.approx(37)
    assert abs(low["peak_bin_hz"] - 12000) < 1000


def test_relay_components_obey_path_lengths_and_rates(client):
    request = dict(
        acoustic_range_m=1500,
        rf_range_km=300,
        acoustic_data_rate_bps=8000,
        rf_data_rate_bps=8e6,
        processing_delay_ms=0,
    )
    result = post(client, "/relay-buoy/latency-breakdown", **request)
    assert result["packet_size_bytes"] == 1000
    assert result["components_ms"] == {
        "acoustic_propagation": 1000,
        "acoustic_transmission": 1000,
        "rf_propagation": 1,
        "rf_transmission": 1,
        "buoy_processing": 0,
    }
    assert result["total_latency_ms"] == 2002
    empty = post(
        client,
        "/relay-buoy/simulate",
        duration_s=1,
        uplink_packet_rate_hz=0,
        downlink_packet_rate_hz=0,
    )
    assert empty["packets_offered"] == empty["packets_transmitted"] == 0
    assert empty["packet_delivery_ratio"] is None and empty["latency"]["total_avg_ms"] is None


@pytest.mark.parametrize("domain", ["acoustic", "rf", "optical"])
def test_default_link_arguments_round_trip_and_margin_is_signed(client, domain):
    params = client.get(ROOT + "/link-budget/defaults/" + domain).json()
    result = post(client, "/link-budget/" + domain, **params)
    assert result["domain"] == domain and result["params"] == params
    assert result["fade_margin_db"] == pytest.approx(result["snr_db"] - result["required_snr_db"])
    conversion = 3 if domain == "optical" else 0
    assert result["conversion_loss_db"] == conversion
    assert result["bandwidth_hz"] == (100e6 if domain == "optical" else params["bandwidth_hz"])
    assert result["rx_signal_power_db"] == pytest.approx(
        result["tx_power_db"]
        + result["tx_gain_db"]
        + result["rx_gain_db"]
        - result["path_loss_db"]
        - conversion
    )


def test_radio_acoustic_and_optical_units_and_loss_trends(client):
    rf = post(client, "/link-budget/rf", frequency_ghz=2.4, tx_power_dbm=30, range_km=100)
    farther = post(client, "/link-budget/rf", frequency_ghz=2.4, tx_power_dbm=30, range_km=200)
    assert farther["path_loss_db"] - rf["path_loss_db"] == pytest.approx(20 * math.log10(2))
    acoustic = post(client, "/link-budget/acoustic", frequency_hz=25000)
    assert acoustic == post(client, "/link-budget/acoustic", frequency_khz=25)
    optical = post(
        client, "/link-budget/optical", range_m=10, pointing_error_mrad=0, turbidity_ntu=1
    )
    assert optical["path_loss_db"] == pytest.approx(10 * math.log10(math.e) * 0.25 * 10)
    assert optical["additional_losses_db"] == 0
    cloudy = post(
        client, "/link-budget/optical", range_m=10, pointing_error_mrad=0, turbidity_ntu=5
    )
    assert cloudy["snr_db"] < optical["snr_db"]


@pytest.mark.parametrize(
    "path,body",
    [
        ("/ofdm/simulate", {"fft_size": 1}),
        ("/ofdm/simulate", {"fft_size": 32, "cp_length": 33}),
        ("/ofdm/simulate", {"num_bits": 1000000}),
        ("/ofdm/simulate", {"num_bits": 100, "num_symbols": 2}),
        ("/ofdm/simulate", {"modulation": "unsupported"}),
        ("/spectrum/sense", {"num_users": 4}),
        ("/spectrum/sense", {"carrier_freq_hz": 24000}),
        ("/spectrum/sense", {"duration_s": 1e9}),
        ("/spectrum/sense", {"signal_type": "ofdm"}),
        ("/relay-buoy/simulate", {"num_auvs": 2}),
        ("/relay-buoy/latency-breakdown", {"acoustic_data_rate_bps": 0}),
        ("/coding/compare-ber", {"fec_types": ["rs"]}),
        ("/coding/compare-ber", {"fec_types": ["ldpc"]}),
        ("/coding/compare-ber", {"fec_types": ["none", "none"]}),
        ("/coding/compare-ber", {"flip_probability": 0, "num_points": 10}),
        ("/link-budget/rf", {"range_m": 500}),
        ("/link-budget/optical", {"frequency_khz": 25}),
        ("/link-budget/acoustic", {"bandwidth_hz": 0}),
        ("/link-budget/acoustic", {"tx_power_db": True}),
    ],
)
def test_invalid_or_unmodeled_controls_are_rejected(client, path, body):
    assert client.post(ROOT + path, json=body).status_code == 422
