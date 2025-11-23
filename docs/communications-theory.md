# Underwater Acoustic Communications Theory

## Table of Contents
1. [Introduction](#introduction)
2. [Channel Characteristics](#channel-characteristics)
3. [Modulation Schemes](#modulation-schemes)
4. [OFDM for Underwater Channels](#ofdm-for-underwater-channels)
5. [Channel Coding](#channel-coding)
6. [MAC Protocols](#mac-protocols)
7. [Network Routing](#network-routing)
8. [LPI Waveforms](#lpi-waveforms)
9. [Link Budget Analysis](#link-budget-analysis)
10. [Performance Metrics](#performance-metrics)

## Introduction

Underwater acoustic (UWA) communications faces unique challenges compared to radio frequency systems:

- **Limited Bandwidth**: kHz vs MHz for RF
- **Long Propagation Delays**: Sound speed ~1500 m/s vs 3×10⁸ m/s for EM
- **Severe Multipath**: Surface, bottom, and volume reflections
- **Time-Varying Channels**: Platform motion and surface waves
- **High Attenuation**: Frequency and range dependent

### Frequency Bands

**UWA Frequency Allocation**:
- **VLF** (< 1 kHz): Very long range (> 100 km), very low data rate
- **LF** (1-10 kHz): Long range (10-100 km), low data rate (< 1 kbps)
- **MF** (10-50 kHz): Medium range (1-10 km), medium data rate (1-10 kbps)
- **HF** (> 50 kHz): Short range (< 1 km), high data rate (> 10 kbps)

**Range-Bandwidth Tradeoff**:
```
Bandwidth ∝ 1 / Range
```

## Channel Characteristics

### Path Loss

**Thorp's Formula** (absorption):
```
α(f) = 0.11·f²/(1+f²) + 44·f²/(4100+f²) + 2.75×10⁻⁴·f² + 0.003  (dB/km)
```

Where f is frequency in kHz.

**Total Path Loss**:
```
PL(r, f) = k·10log₁₀(r) + α(f)·r
```

Where:
- `k`: Spreading factor (10 for cylindrical, 20 for spherical)
- `r`: Range (km)
- `α(f)`: Absorption coefficient (dB/km)

**Key Insights**:
- High frequencies: Higher data rates but severe attenuation
- Low frequencies: Lower attenuation but limited bandwidth
- Optimal frequency depends on range

### Multipath Propagation

**Channel Impulse Response**:
```
h(t) = ∑ a_i(t) δ(t - τ_i(t)) e^(jφ_i(t))
```

Where:
- `a_i(t)`: Amplitude of path i
- `τ_i(t)`: Delay of path i
- `φ_i(t)`: Phase of path i

**Delay Spread**:
```
σ_τ = √(∫ (t-τ_mean)² |h(t)|² dt)
```

Typical values: 1-50 ms depending on depth and range.

**Coherence Bandwidth**:
```
B_c ≈ 1 / (2π·σ_τ)
```

Channels with B_signal > B_c are frequency-selective (require equalization).

### Doppler Spread

Platform motion causes frequency shifts:

```
Doppler Shift:
f_d = (v/c)·f_c
```

Where:
- `v`: Relative velocity (m/s)
- `c`: Sound speed (~1500 m/s)
- `f_c`: Carrier frequency (Hz)

**Example**: 2 m/s relative velocity at 25 kHz carrier:
```
f_d = (2/1500)·25000 = 33 Hz
```

**Coherence Time**:
```
T_c ≈ 1 / (2·B_d)
```

Where B_d is Doppler spread.

## Modulation Schemes

### Phase Shift Keying (PSK)

**BPSK** (Binary PSK):
```
s(t) = A·cos(2πf_c·t + θ_i),  θ_i ∈ {0, π}
```

- 1 bit/symbol
- Robust to noise
- Simple demodulation

**QPSK** (Quadrature PSK):
```
θ_i ∈ {π/4, 3π/4, 5π/4, 7π/4}
```

- 2 bits/symbol
- 2× spectral efficiency vs BPSK
- More sensitive to phase noise

**8-PSK**:
```
θ_i ∈ {0, π/4, π/2, 3π/4, π, 5π/4, 3π/2, 7π/4}
```

- 3 bits/symbol
- 3× spectral efficiency vs BPSK
- Requires higher SNR

### Quadrature Amplitude Modulation (QAM)

**QAM-16**:
- 4 bits/symbol
- 16 constellation points
- Amplitude + phase modulation

**QAM-64**:
- 6 bits/symbol
- 64 constellation points
- High spectral efficiency but sensitive to noise

**Bit Error Rate (BER) Performance**:
```
BER_BPSK ≈ Q(√(2·E_b/N_0))
BER_QPSK ≈ Q(√(2·E_b/N_0))  (same as BPSK)
BER_QAM ≈ 4·Q(√(3·E_b/N_0 / (M-1)))  for M-QAM
```

Where Q(x) is the Q-function (tail probability of Gaussian).

### Adaptive Modulation

Select modulation based on channel conditions:

**SNR Thresholds** (typical):
- BPSK: SNR > 5 dB
- QPSK: SNR > 10 dB
- 8-PSK: SNR > 15 dB
- QAM-16: SNR > 18 dB
- QAM-64: SNR > 24 dB

**Benefits**:
- Maximize throughput in good conditions
- Maintain connectivity in poor conditions
- Respond to time-varying channels

## OFDM for Underwater Channels

### Orthogonal Frequency Division Multiplexing

**Concept**:
- Split wideband signal into N narrowband subcarriers
- Each subcarrier experiences flat fading
- Orthogonality eliminates inter-carrier interference

**OFDM Signal**:
```
s(t) = ∑_{k=0}^{N-1} X_k · e^(j2π·k·Δf·t)
```

Where:
- `X_k`: Data symbol on subcarrier k
- `Δf = 1/T_s`: Subcarrier spacing
- `N`: Number of subcarriers

**Cyclic Prefix**:
- Add guard interval to combat multipath
- Copy last N_cp samples to beginning
- Length: N_cp > delay spread

**Advantages for UWA**:
- Handles frequency-selective fading
- Efficient FFT implementation
- Per-subcarrier equalization
- Robust to intersymbol interference (ISI)

**Challenges**:
- Sensitive to Doppler (destroys orthogonality)
- High peak-to-average power ratio (PAPR)
- Requires accurate synchronization

### Zero-Forcing Equalization

Per-subcarrier equalization:
```
X̂_k = Y_k / H_k
```

Where:
- `Y_k`: Received symbol on subcarrier k
- `H_k`: Channel frequency response at subcarrier k
- `X̂_k`: Equalized symbol

**Noise Enhancement**:
- Amplifies noise when |H_k| small
- MMSE equalization preferred in practice

## Channel Coding

### Forward Error Correction (FEC)

Add redundancy to detect/correct errors without retransmission.

**Code Rate**:
```
R = k/n
```

Where k information bits encoded into n total bits.

### Block Codes

**Hamming (7,4)**:
- 4 information bits → 7 coded bits
- Rate 4/7 = 0.57
- Corrects 1-bit errors

**Reed-Solomon (n, k)**:
- Typically (255, 223) for UWA
- Rate 223/255 = 0.875
- Corrects (n-k)/2 symbol errors
- Excellent burst error correction

### Convolutional Codes

**Constraint Length K**:
- Encoder has K-1 memory elements
- Typical K = 7-9 for UWA

**Code Rate**:
- 1/2: Each bit produces 2 coded bits
- 1/3: Each bit produces 3 coded bits

**Viterbi Decoding**:
- Maximum likelihood sequence estimation
- Complexity: O(2^K)

**Performance**:
```
Coding Gain: 3-6 dB at BER = 10⁻⁵
```

### Interleaving

Spread burst errors across codewords:

**Block Interleaver**:
- Write data by rows
- Read data by columns
- Depth: Match expected burst length

**Benefits**:
- Converts burst errors to random errors
- Improves FEC performance
- Essential for UWA multipath channels

## MAC Protocols

### ALOHA

**Pure ALOHA**:
- Transmit immediately when data available
- Listen for ACK
- Retransmit if collision

**Throughput**:
```
S = G·e^(-2G)
```

Maximum: S_max = 18.4% at G = 0.5

**Slotted ALOHA**:
- Transmissions synchronized to time slots
- Reduces collision window

**Throughput**:
```
S = G·e^(-G)
```

Maximum: S_max = 36.8% at G = 1

### CSMA/CA (Carrier Sense Multiple Access with Collision Avoidance)

**Algorithm**:
1. Sense channel before transmitting
2. If busy, wait random backoff time
3. Transmit if channel idle
4. Exponential backoff on collision

**Challenges for UWA**:
- Long propagation delay masks carrier
- Hidden terminal problem
- Exposed terminal problem

**RTS/CTS Handshake**:
- Request-to-Send (RTS) → Clear-to-Send (CTS)
- Reserves channel
- Mitigates hidden terminal problem

### TDMA (Time Division Multiple Access)

**Concept**:
- Divide time into slots
- Assign slots to nodes
- Collision-free access

**Advantages**:
- Guaranteed bandwidth
- No collisions
- Predictable latency

**Challenges**:
- Requires time synchronization
- Slot allocation overhead
- Inefficient for bursty traffic

## Network Routing

### Flooding

**Algorithm**:
- Node broadcasts packet to all neighbors
- Neighbors rebroadcast (with TTL limit)
- Destination receives multiple copies

**Advantages**:
- Simple, no topology knowledge required
- Robust to node mobility

**Disadvantages**:
- Broadcast storm (O(N²) transmissions)
- High energy consumption
- Network congestion

### Dijkstra's Shortest Path

**Algorithm**:
1. Maintain distance to all nodes
2. Select unvisited node with minimum distance
3. Update distances to neighbors
4. Repeat until destination reached

**Complexity**: O(N² log N)

**Advantages**:
- Optimal path (minimum hop count or cost)
- Well-established algorithm

**Disadvantages**:
- Requires global topology knowledge
- Poor performance with mobility
- Overhead of topology maintenance

### Geographic Routing

**Vector-Based Forwarding (VBF)**:
- Forwards packets toward target along virtual pipe
- Nodes within routing pipe relay packet
- Others drop packet

**Pipe Radius**:
```
R_pipe = f(distance to target, node density)
```

**Advantages**:
- No global topology required
- Scalable
- Adapts to mobility

### Depth-Based Routing (DBR)

**Concept**:
- Packets forwarded to shallower nodes
- Exploits depth stratification
- Suitable for sensor data collection to surface

**Forwarding Decision**:
```
Forward if: depth_receiver < depth_sender
```

**Advantages**:
- Simple
- Energy efficient (leverages buoyancy)
- No position information required

## LPI Waveforms

### Direct Sequence Spread Spectrum (DSSS)

**Concept**:
- Multiply data signal by high-rate PN sequence
- Spreads energy across wide bandwidth

**Signal**:
```
s(t) = d(t)·c(t)·cos(2πf_c·t)
```

Where:
- `d(t)`: Data signal (bit rate R_b)
- `c(t)`: PN code (chip rate R_c)

**Processing Gain**:
```
G_p = 10·log₁₀(R_c / R_b)  (dB)
```

**Detection Probability**:
```
P_d ∝ 1 / G_p
```

Higher spreading reduces detectability.

### Frequency Hopping Spread Spectrum (FHSS)

**Concept**:
- Rapidly switch carrier frequency
- Pseudorandom hopping pattern

**Hop Rate**:
- Slow FHSS: Multiple bits per hop
- Fast FHSS: Multiple hops per bit

**Advantages**:
- Resistant to narrowband jamming
- Low probability of intercept
- Frequency diversity

**Challenges**:
- Requires frequency synchronization
- Doppler affects all hops differently

### LFM Chirp

**Linear Frequency Modulation**:
```
f(t) = f_0 + k·t
```

Where k is chirp rate (Hz/s).

**Matched Filter**:
- Compress chirped signal to narrow pulse
- Processing gain: BT (bandwidth-time product)

**Applications**:
- Radar and sonar
- Spread spectrum communications
- Time-frequency diversity

## Link Budget Analysis

### Link Equation

**Received Power**:
```
P_rx = P_tx - PL(r, f) - NL + G_tx + G_rx  (dB)
```

Where:
- `P_tx`: Transmit power (dB re 1μPa @ 1m)
- `PL`: Path loss (dB)
- `NL`: Noise level (dB)
- `G_tx, G_rx`: Transducer gains (dB)

### Noise Sources

**Ambient Noise**:
- Shipping: Dominant at low frequencies (< 1 kHz)
- Wind/waves: Dominant at mid frequencies (1-50 kHz)
- Thermal: Dominant at high frequencies (> 50 kHz)

**Wenz Curves**: Empirical models for ambient noise vs frequency.

**Self-Noise**:
- Platform propulsion
- Flow noise
- Cavitation

### SNR Calculation

```
SNR = P_rx - N  (dB)
```

Where N is noise power in signal bandwidth.

**Required SNR**:
- BPSK: 5-10 dB for BER = 10⁻³
- QPSK: 10-15 dB
- QAM-64: 24-30 dB

### Range Equation

**Maximum Range**:
```
r_max = ((P_tx + G_tx + G_rx - SNR_min - N) / (k + α(f)))^(1/k)
```

Solve for range given link parameters.

## Performance Metrics

### Bit Error Rate (BER)

**Uncoded BER**:
- BPSK: 10⁻³ to 10⁻⁵ typical
- With FEC: 10⁻⁶ to 10⁻⁹ achievable

### Throughput

**Effective Throughput**:
```
T_eff = R_data · (1 - BER)^L · P_delivery
```

Where:
- `R_data`: Raw data rate (bps)
- `L`: Packet length (bits)
- `P_delivery`: Probability of successful delivery

### Latency

**Total Latency**:
```
L_total = L_prop + L_proc + L_queue + L_tx
```

Where:
- `L_prop`: Propagation delay (r/c)
- `L_proc`: Processing delay
- `L_queue`: Queue wait time
- `L_tx`: Transmission time (packet_size / data_rate)

**UWA Propagation**:
- 1 km: ~0.67 s
- 10 km: ~6.7 s

### Energy Efficiency

**Energy per Bit**:
```
E_b = (P_tx + P_rx + P_proc) / R_data
```

**Network Lifetime**:
Minimize transmissions through efficient MAC and routing.

## References

1. Stojanovic, M., & Preisig, J. (2009). "Underwater acoustic communication channels: Propagation models and statistical characterization." *IEEE Communications Magazine*.
2. Kilfoyle, D. B., & Baggeroer, A. B. (2000). "The state of the art in underwater acoustic telemetry." *IEEE Journal of Oceanic Engineering*.
3. Chitre, M., et al. (2008). "Underwater acoustic communications and networking: Recent advances and future challenges." *Marine Technology Society Journal*.
4. Akyildiz, I. F., et al. (2005). "Underwater acoustic sensor networks: Research challenges." *Ad Hoc Networks*.
