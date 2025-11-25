'use client';

import React from 'react';
import Link from 'next/link';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';

export default function CommunicationsSimulationsPage() {
  const simulations = [
    {
      title: 'Modulation Schemes',
      path: '/simulations/comms/modulation',
      description: 'Compare BPSK, QPSK, 8-PSK, and QAM modulation with BER analysis',
      features: ['Constellation diagrams', 'BER vs SNR curves', 'Spectral efficiency'],
      category: 'Physical Layer',
    },
    {
      title: 'OFDM Transmission',
      path: '/simulations/comms/ofdm',
      description: 'Orthogonal Frequency Division Multiplexing for multipath channels',
      features: ['Subcarrier allocation', 'Cyclic prefix', 'Frequency-selective fading'],
      category: 'Physical Layer',
    },
    {
      title: 'Channel Model',
      path: '/simulations/comms/channel',
      description: 'Underwater acoustic channel with multipath, Doppler, and delay spread',
      features: ['Impulse response', 'Frequency response', 'Coherence bandwidth'],
      category: 'Physical Layer',
    },
    {
      title: 'Forward Error Correction',
      path: '/simulations/comms/fec',
      description: 'Error correction codes: Repetition, Hamming, Reed-Solomon, Convolutional',
      features: ['Coding gain', 'BER improvement', 'Rate/performance tradeoffs'],
      category: 'Data Link',
    },
    {
      title: 'MAC Protocols',
      path: '/simulations/comms/mac',
      description: 'Medium Access Control: ALOHA, CSMA/CA, TDMA comparison',
      features: ['Throughput analysis', 'Collision avoidance', 'Channel utilization'],
      category: 'Data Link',
    },
    {
      title: 'Link Budget Calculator',
      path: '/simulations/comms/link-budget',
      description: 'Calculate end-to-end link margins and communication range',
      features: ['TX/RX power', 'Path loss', 'SNR margins'],
      category: 'Physical Layer',
    },
    {
      title: 'Doppler Effect',
      path: '/simulations/comms/doppler',
      description: 'Frequency shifts due to relative motion in acoustic channels',
      features: ['Frequency shift calculation', 'Waveform visualization', 'Compensation techniques'],
      category: 'Physical Layer',
    },
    {
      title: 'LPI Waveforms',
      path: '/simulations/comms/lpi',
      description: 'Low Probability of Intercept: DSSS, FHSS, Chirp spread spectrum',
      features: ['Processing gain', 'Covertness metrics', 'Jam resistance'],
      category: 'Security',
    },
    {
      title: 'Relay Buoy Gateway',
      path: '/simulations/comms/relay',
      description: 'Surface relay architecture bridging acoustic and RF networks',
      features: ['Network topology', 'Link budget', 'Coverage analysis'],
      category: 'Network',
    },
    {
      title: 'Routing Protocols',
      path: '/simulations/comms/routing',
      description: 'Multi-hop routing: Flooding, Dijkstra, VBF, DBR',
      features: ['Path selection', 'Energy efficiency', 'Protocol comparison'],
      category: 'Network',
    },
    {
      title: 'Spectrum Sensing',
      path: '/simulations/comms/spectrum',
      description: 'Cognitive radio and dynamic spectrum access',
      features: ['PSD analysis', 'Interferer detection', 'Channel availability'],
      category: 'Physical Layer',
    },
  ];

  const categories = ['Physical Layer', 'Data Link', 'Network', 'Security'];

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="space-y-2">
        <h1 className="text-3xl font-bold">Communications Simulations</h1>
        <p className="text-muted-foreground">
          Underwater acoustic communications with adaptive modulation, channel coding, and network protocols.
        </p>
      </div>

      <Card className="bg-gradient-to-r from-green-50 to-emerald-50 dark:from-green-950 dark:to-emerald-950">
        <CardHeader>
          <CardTitle>About Underwater Acoustic Communications</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <p className="text-sm">
            Underwater acoustic channels pose unique challenges: limited bandwidth (kHz vs MHz for RF), long propagation
            delays, severe multipath, time-varying Doppler, and high attenuation. AURORA-NAV demonstrates advanced
            techniques for reliable data transmission in this hostile environment.
          </p>
          <div className="grid grid-cols-1 md:grid-cols-4 gap-4 text-sm">
            <div className="space-y-1">
              <div className="font-semibold text-green-600 dark:text-green-400">Physical Layer</div>
              <p className="text-muted-foreground">
                Modulation, OFDM, FEC, and channel modeling for robust transmission over multipath fading channels.
              </p>
            </div>
            <div className="space-y-1">
              <div className="font-semibold text-emerald-600 dark:text-emerald-400">Data Link</div>
              <p className="text-muted-foreground">
                MAC protocols and error correction for reliable data delivery with collision avoidance.
              </p>
            </div>
            <div className="space-y-1">
              <div className="font-semibold text-teal-600 dark:text-teal-400">Network</div>
              <p className="text-muted-foreground">
                Multi-hop routing and relay architectures for extended range and network connectivity.
              </p>
            </div>
            <div className="space-y-1">
              <div className="font-semibold text-cyan-600 dark:text-cyan-400">Security</div>
              <p className="text-muted-foreground">
                LPI waveforms and spread spectrum for covert communications and jam resistance.
              </p>
            </div>
          </div>
        </CardContent>
      </Card>

      {categories.map((category) => (
        <div key={category} className="space-y-4">
          <h2 className="text-2xl font-semibold">{category}</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {simulations.filter((s) => s.category === category).map((simulation) => (
              <Card key={simulation.path} className="flex flex-col">
                <CardHeader>
                  <div className="flex items-start justify-between mb-2">
                    <CardTitle className="text-lg">{simulation.title}</CardTitle>
                    <Badge variant="outline" className="text-xs">
                      {simulation.category}
                    </Badge>
                  </div>
                  <CardDescription>{simulation.description}</CardDescription>
                </CardHeader>
                <CardContent className="flex-1 flex flex-col justify-between">
                  <div className="space-y-2 mb-4">
                    <p className="text-xs font-semibold text-muted-foreground">Key Features:</p>
                    <ul className="text-xs space-y-1">
                      {simulation.features.map((feature, idx) => (
                        <li key={idx} className="flex items-start gap-2">
                          <span className="text-green-600 dark:text-green-400">•</span>
                          <span>{feature}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                  <Link href={simulation.path}>
                    <Button className="w-full" variant="default">
                      Launch Simulation
                    </Button>
                  </Link>
                </CardContent>
              </Card>
            ))}
          </div>
        </div>
      ))}

      <Card>
        <CardHeader>
          <CardTitle>Technical Challenges</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6 text-sm">
            <div className="space-y-3">
              <div>
                <div className="font-semibold mb-1">Bandwidth Limitation</div>
                <p className="text-muted-foreground">
                  Available bandwidth scales inversely with range. Long-range (&gt;10km) links limited to &lt;1 kHz,
                  while short-range (&lt;100m) can achieve 100+ kHz.
                </p>
              </div>
              <div>
                <div className="font-semibold mb-1">Multipath Propagation</div>
                <p className="text-muted-foreground">
                  Surface, bottom, and volume reflections cause severe intersymbol interference. OFDM and
                  equalizers are essential for reliable high-rate communications.
                </p>
              </div>
              <div>
                <div className="font-semibold mb-1">Doppler Spread</div>
                <p className="text-muted-foreground">
                  Platform motion causes frequency shifts up to ±1% of carrier frequency. Doppler estimation
                  and compensation required for coherent modulation.
                </p>
              </div>
            </div>
            <div className="space-y-3">
              <div>
                <div className="font-semibold mb-1">High Propagation Delay</div>
                <p className="text-muted-foreground">
                  Sound speed ~1500 m/s results in round-trip delays of seconds for km-scale networks.
                  Traditional ARQ protocols inefficient; FEC preferred.
                </p>
              </div>
              <div>
                <div className="font-semibold mb-1">Time Variation</div>
                <p className="text-muted-foreground">
                  Channel coherence time often &lt;1 second due to surface waves and platform motion.
                  Adaptive modulation and coding essential for link stability.
                </p>
              </div>
              <div>
                <div className="font-semibold mb-1">Energy Constraints</div>
                <p className="text-muted-foreground">
                  Battery-powered AUVs require energy-efficient protocols. Transmit power dominates energy
                  budget; MAC and routing must minimize transmissions.
                </p>
              </div>
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
