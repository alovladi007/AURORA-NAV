/**
 * Home page - Landing page showcasing all AURORA-NAV features.
 */
'use client';

import Link from 'next/link';
import Image from 'next/image';
import { ArrowUpRight } from 'lucide-react';
import { useState } from 'react';
import { useAuth } from '@/lib/auth-context';
import { Button } from '@/components/ui/button';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';

const api = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
const repository = 'https://github.com/alovladi007/AURORA-NAV';

export default function HomePage() {
  const [reliefError, setReliefError] = useState(false);
  const { isAuthenticated, user } = useAuth();

  interface Feature {
    title: string;
    description: string;
    icon: React.ReactNode;
    href: string;
    color: string;
    stats: string;
    requiresAuth?: boolean;
  }

  const features: Feature[] = [
    {
      title: 'Navigation Simulations',
      description: 'Multi-sensor fusion for GPS-denied underwater navigation with INS, DVL, LBL, and EKF.',
      icon: (
        <svg className="w-8 h-8" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M9 20l-5.447-2.724A1 1 0 013 16.382V5.618a1 1 0 011.447-.894L9 7m0 13l6-3m-6 3V7m6 10l4.553 2.276A1 1 0 0021 18.382V7.618a1 1 0 00-.553-.894L15 4m0 13V4m0 0L9 7" />
        </svg>
      ),
      href: '/simulations/nav',
      color: 'bg-paper-sunk',
      stats: '8 simulation types',
    },
    {
      title: 'Communications',
      description: 'Underwater acoustic communications with modulation, OFDM, channel modeling, and MAC protocols.',
      icon: (
        <svg className="w-8 h-8" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M8.111 16.404a5.5 5.5 0 017.778 0M12 20h.01m-7.08-7.071c3.904-3.905 10.236-3.905 14.141 0M1.394 9.393c5.857-5.857 15.355-5.857 21.213 0" />
        </svg>
      ),
      href: '/simulations/comms',
      color: 'bg-paper-sunk',
      stats: '11 simulation types',
    },
    {
      title: 'Machine Learning',
      description: 'Explore channel prediction, INS error correction and anomaly detection with simulation data.',
      icon: (
        <svg className="w-8 h-8" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M9.75 17L9 20l-1 1h8l-1-1-.75-3M3 13h18M5 17h14a2 2 0 002-2V5a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" />
        </svg>
      ),
      href: '/simulations/ml',
      color: 'bg-paper-sunk',
      stats: '5 research labs',
    },
    {
      title: 'Enterprise Dashboard',
      description: 'Manage organizations, projects, missions, and simulation runs in a shared workspace.',
      icon: (
        <svg className="w-8 h-8" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M4 6a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2H6a2 2 0 01-2-2V6zM14 6a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2h-2a2 2 0 01-2-2V6zM4 16a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2H6a2 2 0 01-2-2v-2zM14 16a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2h-2a2 2 0 01-2-2v-2z" />
        </svg>
      ),
      href: '/orgs',
      color: 'bg-paper-sunk',
      stats: 'Full management suite',
    },
  ];

  const capabilities = [
    { label: 'Regional relief', value: '77.76M', desc: 'Source cells · NOAA ETOPO 2022' },
    { label: 'Ocean profiles', value: '20,235', desc: 'Gridded profiles · World Ocean Atlas 2023' },
    { label: 'Atlantic storms', value: '1,988', desc: 'Best tracks · 1851–2025' },
    { label: 'Buoy archive', value: '15 sites', desc: 'Hourly observations · 2005–2025' },
  ];

  return (
    <div className="min-h-screen">
      <section className="bg-paper border-b border-rule">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-10 lg:py-16 grid lg:grid-cols-2 items-center gap-9 lg:gap-14">
          <div>
            <p className="eyebrow mb-4">ATLAS Robotics &amp; Sensors · Ocean research</p>
            <h1 className="text-4xl md:text-5xl mb-5">AURORA-NAV</h1>
            <p className="text-lg md:text-xl text-ink-body mb-8">
              Explore the Caribbean from the seafloor to the surface. Compare storm tracks
              with buoy observations, study underwater sound and run navigation simulations.
            </p>
            <div className="flex flex-wrap gap-3">
              <Button asChild size="lg" className="bg-accent hover:bg-accent-hover text-white px-6">
                <Link href="/geoantilles">Open GeoAntilles <ArrowUpRight size={18} className="ml-2" /></Link>
              </Button>
              <Button asChild size="lg" variant="outline" className="border-rule-strong text-ink hover:bg-paper-alt px-6">
                <Link href="/simulations">Explore simulations</Link>
              </Button>
            </div>
            <p className="mt-5 text-sm text-ink-muted">
              {isAuthenticated ? <Link href="/orgs" className="underline">Dashboard for {user?.email}</Link> :
              <>Public archives are open. <Link href="/signup" className="underline">Create an account</Link> to organize projects.</>}
            </p>
          </div>
          <Link href="/geoantilles" className="group block overflow-hidden rounded-xl bg-[#102b44] text-white border border-rule">
            <div className="relative aspect-[3/2]">
              {!reliefError ? (
                <Image unoptimized priority fill
                  alt="Shaded elevation of the Caribbean with dark blue ocean basins and green island relief"
                  src={api + '/api/v1/relief/map.png?layer=mean'}
                  onError={() => setReliefError(true)}
                />
              ) : (
                <p className="absolute inset-0 flex items-center justify-center p-6">Map unavailable. Check the data service.</p>
              )}
              <span className="absolute left-4 top-4 rounded bg-[#0a223ae6] px-3 py-2 text-xs uppercase tracking-widest">GeoAntilles</span>
            </div>
            <div className="flex justify-between items-center gap-2 px-5 py-3">
              <span className="text-sm">Caribbean relief · NOAA ETOPO 2022</span>
              <ArrowUpRight size={18} className="shrink-0 transition-transform group-hover:translate-x-1" aria-hidden />
            </div>
          </Link>
        </div>
      </section>

      {/* Stats Section */}
      <section className="bg-surface border-b border-rule">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-8">
            {capabilities.map((cap, idx) => (
              <div key={idx} className="text-center">
                <div className="text-3xl font-bold text-accent">{cap.value}</div>
                <div className="text-sm font-medium text-ink">{cap.label}</div>
                <div className="text-xs text-ink-muted">{cap.desc}</div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Features Section */}
      <section className="py-16 bg-paper">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="text-center mb-12">
            <h2 className="text-3xl font-bold text-ink mb-4">
              Simulation and project tools
            </h2>
            <p className="text-ink-body max-w-2xl mx-auto">
              Test how sensor errors, communication settings and ocean conditions influence a simulated mission.
            </p>
          </div>

          <div className="grid md:grid-cols-2 lg:grid-cols-4 gap-6">
            {features.map((feature) => {
              const isLocked = feature.requiresAuth && !isAuthenticated;

              return (
                <Card
                  key={feature.href}
                  className={`relative overflow-hidden transition-all hover:shadow-none border border-rule ${
                    isLocked ? 'opacity-75' : ''
                  }`}
                >
                  <div className={`absolute top-0 left-0 right-0 h-1 bg-rule`}></div>
                  <CardHeader>
                    <div className={`w-14 h-14 rounded-md bg-ink flex items-center justify-center text-white mb-4`}>
                      {feature.icon}
                    </div>
                    <CardTitle className="text-lg flex items-center gap-2">
                      {feature.title}
                      {isLocked && (
                        <svg className="w-4 h-4 text-ink-muted" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z" />
                        </svg>
                      )}
                    </CardTitle>
                    <CardDescription>{feature.description}</CardDescription>
                  </CardHeader>
                  <CardContent>
                    <div className="flex items-center justify-between">
                      <span className="text-sm text-ink-muted">{feature.stats}</span>
                      {isLocked ? (
                        <Link href="/login">
                          <Button variant="ghost" size="sm" className="text-accent">
                            Sign in to access
                          </Button>
                        </Link>
                      ) : (
                        <Link href={feature.href}>
                          <Button variant="ghost" size="sm" className="text-accent">
                            Explore
                            <svg className="w-4 h-4 ml-1" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" />
                            </svg>
                          </Button>
                        </Link>
                      )}
                    </div>
                  </CardContent>
                </Card>
              );
            })}
          </div>
        </div>
      </section>

      {/* Quick Access Section */}
      <section className="py-16 bg-surface">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="grid md:grid-cols-2 gap-8">
            {/* Simulation Categories */}
            <div>
              <h3 className="text-xl font-bold text-ink mb-6">Quick Access</h3>
              <div className="space-y-3">
                {[
                  { label: 'INS Drift Simulation', href: '/simulations/nav/ins', tag: 'Navigation' },
                  { label: 'DVL Velocity Measurements', href: '/simulations/nav/dvl', tag: 'Navigation' },
                  { label: 'Extended Kalman Filter', href: '/simulations/nav/ekf', tag: 'Navigation' },
                  { label: 'Modulation Schemes', href: '/simulations/comms/modulation', tag: 'Comms' },
                  { label: 'OFDM Transmission', href: '/simulations/comms/ofdm', tag: 'Comms' },
                  { label: 'Channel Prediction', href: '/simulations/ml/channel-prediction', tag: 'ML' },
                ].map((item) => (
                  <Link
                    key={item.href}
                    href={item.href}
                    className="flex items-center justify-between p-3 bg-paper rounded-lg hover:bg-paper-alt transition-colors"
                  >
                    <span className="text-ink">{item.label}</span>
                    <span className="text-xs px-2 py-1 bg-accent-soft text-accent rounded">
                      {item.tag}
                    </span>
                  </Link>
                ))}
              </div>
            </div>

            {/* API & Docs */}
            <div>
              <h3 className="text-xl font-bold text-ink mb-6">Resources</h3>
              <div className="space-y-4">
                <a
                  href={api + '/api/v1/docs'}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="block p-4 bg-paper rounded-lg hover:bg-paper-alt transition-colors"
                >
                  <div className="flex items-center gap-3">
                    <div className="w-10 h-10 bg-emerald-50 rounded-lg flex items-center justify-center">
                      <svg className="w-5 h-5 text-emerald-700" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                      </svg>
                    </div>
                    <div>
                      <div className="font-medium text-ink">API Documentation</div>
                      <div className="text-sm text-ink-muted">Swagger/OpenAPI interactive docs</div>
                    </div>
                  </div>
                </a>

                <div className="p-4 bg-paper-alt rounded-md border border-rule">
                  <h4 className="font-medium text-ink mb-2">System Status</h4>
                  <div className="space-y-2 text-sm">
                    <div className="flex items-center gap-2">
                      <div className="w-2 h-2 bg-emerald-700 rounded-full"></div>
                      <span className="text-ink-body">Backend API: connected</span>
                    </div>
                    <div className="flex items-center gap-2">
                      <div className="w-2 h-2 bg-emerald-700 rounded-full"></div>
                      <span className="text-ink-body">Frontend: Running on port 5003</span>
                    </div>
                    <div className="flex items-center gap-2">
                      <div className="w-2 h-2 bg-emerald-700 rounded-full"></div>
                      <span className="text-ink-body">Database: PostgreSQL + PostGIS</span>
                    </div>
                  </div>
                </div>

                {!isAuthenticated && (
                  <div className="p-4 bg-paper rounded-lg">
                    <h4 className="font-medium text-ink mb-2">Get Full Access</h4>
                    <p className="text-sm text-ink-body mb-3">
                      Sign up to access project management, save simulations, and collaborate with your team.
                    </p>
                    <div className="flex gap-2">
                      <Link href="/signup">
                        <Button size="sm" className="bg-accent hover:bg-accent-hover">
                          Create Account
                        </Button>
                      </Link>
                      <Link href="/login">
                        <Button size="sm" variant="outline">
                          Sign In
                        </Button>
                      </Link>
                    </div>
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Sensor adapters section */}
      <section className="py-16 bg-paper">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="text-center mb-12">
            <h2 className="text-3xl font-bold text-ink mb-4">
              Sensor adapters
            </h2>
            <p className="text-ink-body max-w-2xl mx-auto">
              The sensor manager includes simulated instruments and experimental hardware adapters. These drivers require independent testing with recorded messages and real instruments.
            </p>
          </div>

          <div className="grid md:grid-cols-3 gap-6">
            {/* INS Card */}
            <Card className="relative overflow-hidden">
              <div className="absolute top-0 left-0 right-0 h-px bg-rule"></div>
              <CardHeader>
                <div className="w-14 h-14 rounded-md bg-ink flex items-center justify-center text-white mb-4">
                  <svg className="w-8 h-8" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M9 20l-5.447-2.724A1 1 0 013 16.382V5.618a1 1 0 011.447-.894L9 7m0 13l6-3m-6 3V7m6 10l4.553 2.276A1 1 0 0021 18.382V7.618a1 1 0 00-.553-.894L15 4m0 13V4m0 0L9 7" />
                  </svg>
                </div>
                <CardTitle className="text-lg">Inertial Navigation Systems (INS)</CardTitle>
                <CardDescription>Inertial measurements and orientation</CardDescription>
              </CardHeader>
              <CardContent>
                <ul className="space-y-2">
                  <li className="flex items-center gap-2 text-sm text-ink-body">
                    <div className="w-2 h-2 bg-accent rounded-full"></div>
                    iXblue PHINS
                  </li>
                  <li className="flex items-center gap-2 text-sm text-ink-body">
                    <div className="w-2 h-2 bg-accent rounded-full"></div>
                    SBG Ellipse/Ekinox
                  </li>
                  <li className="flex items-center gap-2 text-sm text-ink-body">
                    <div className="w-2 h-2 bg-accent rounded-full"></div>
                    KVH 1750 FOG
                  </li>
                </ul>
              </CardContent>
            </Card>

            {/* DVL Card */}
            <Card className="relative overflow-hidden">
              <div className="absolute top-0 left-0 right-0 h-px bg-rule"></div>
              <CardHeader>
                <div className="w-14 h-14 rounded-md bg-ink flex items-center justify-center text-white mb-4">
                  <svg className="w-8 h-8" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M13 17h8m0 0V9m0 8l-8-8-4 4-6-6" />
                  </svg>
                </div>
                <CardTitle className="text-lg">Doppler Velocity Logs (DVL)</CardTitle>
                <CardDescription>Velocity and altitude measurements</CardDescription>
              </CardHeader>
              <CardContent>
                <ul className="space-y-2">
                  <li className="flex items-center gap-2 text-sm text-ink-body">
                    <div className="w-2 h-2 bg-green-500 rounded-full"></div>
                    Teledyne RDI
                  </li>
                  <li className="flex items-center gap-2 text-sm text-ink-body">
                    <div className="w-2 h-2 bg-green-500 rounded-full"></div>
                    Nortek DVL1000
                  </li>
                  <li className="flex items-center gap-2 text-sm text-ink-body">
                    <div className="w-2 h-2 bg-green-500 rounded-full"></div>
                    Simulated DVL
                  </li>
                </ul>
              </CardContent>
            </Card>

            {/* Acoustic Modems Card */}
            <Card className="relative overflow-hidden">
              <div className="absolute top-0 left-0 right-0 h-px bg-rule"></div>
              <CardHeader>
                <div className="w-14 h-14 rounded-md bg-ink flex items-center justify-center text-white mb-4">
                  <svg className="w-8 h-8" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M8.111 16.404a5.5 5.5 0 017.778 0M12 20h.01m-7.08-7.071c3.904-3.905 10.236-3.905 14.141 0M1.394 9.393c5.857-5.857 15.355-5.857 21.213 0" />
                  </svg>
                </div>
                <CardTitle className="text-lg">Acoustic Modems</CardTitle>
                <CardDescription>Underwater communication and positioning systems</CardDescription>
              </CardHeader>
              <CardContent>
                <ul className="space-y-2">
                  <li className="flex items-center gap-2 text-sm text-ink-body">
                    <div className="w-2 h-2 bg-ink rounded-full"></div>
                    EvoLogics S2C
                  </li>
                  <li className="flex items-center gap-2 text-sm text-ink-body">
                    <div className="w-2 h-2 bg-ink rounded-full"></div>
                    Simulated modem
                  </li>
                  <li className="flex items-center gap-2 text-sm text-ink-body">
                    <div className="w-2 h-2 bg-ink rounded-full"></div>
                    Acoustic channel simulation
                  </li>
                </ul>
              </CardContent>
            </Card>
          </div>

          <div className="mt-8 text-center">
            <p className="text-sm text-ink-muted">
              Check the driver registry and transport settings before connecting equipment. Simulated data cannot establish field accuracy.
            </p>
          </div>
        </div>
      </section>

      {/* Contact Section */}
      <section className="py-16 bg-surface">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="text-center mb-12">
            <h2 className="text-3xl font-bold text-ink mb-4">
              Get in Touch
            </h2>
            <p className="text-ink-body max-w-2xl mx-auto">
              We&apos;d love to hear from you. Reach out anytime!
            </p>
          </div>

          <div className="grid md:grid-cols-2 gap-12">
            {/* Contact Information */}
            <div>
              <h3 className="text-xl font-bold text-ink mb-6">Contact Information</h3>
              <div className="space-y-6">
                <div className="flex items-start gap-4">
                  <div className="w-12 h-12 bg-accent-soft rounded-lg flex items-center justify-center flex-shrink-0">
                    <svg className="w-6 h-6 text-accent" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M3 8l7.89 5.26a2 2 0 002.22 0L21 8M5 19h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" />
                    </svg>
                  </div>
                  <div>
                    <h4 className="font-semibold text-ink">Email</h4>
                    <a href="mailto:support@aurora-nav.com" className="text-accent hover:underline">
                      support@aurora-nav.com
                    </a>
                  </div>
                </div>

                <div className="flex items-start gap-4">
                  <div className="w-12 h-12 bg-emerald-50 rounded-lg flex items-center justify-center flex-shrink-0">
                    <svg className="w-6 h-6 text-emerald-700" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M3 5a2 2 0 012-2h3.28a1 1 0 01.948.684l1.498 4.493a1 1 0 01-.502 1.21l-2.257 1.13a11.042 11.042 0 005.516 5.516l1.13-2.257a1 1 0 011.21-.502l4.493 1.498a1 1 0 01.684.949V19a2 2 0 01-2 2h-1C9.716 21 3 14.284 3 6V5z" />
                    </svg>
                  </div>
                  <div>
                    <h4 className="font-semibold text-ink">Phone</h4>
                    <a href="tel:+2038640986" className="text-ink-body hover:text-accent">
                      +2038640986
                    </a>
                  </div>
                </div>

                <div className="flex items-start gap-4">
                  <div className="w-12 h-12 bg-paper-sunk rounded-lg flex items-center justify-center flex-shrink-0">
                    <svg className="w-6 h-6 text-ink" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M17.657 16.657L13.414 20.9a1.998 1.998 0 01-2.827 0l-4.244-4.243a8 8 0 1111.314 0z" />
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 11a3 3 0 11-6 0 3 3 0 016 0z" />
                    </svg>
                  </div>
                  <div>
                    <h4 className="font-semibold text-ink">Address</h4>
                    <p className="text-ink-body">
                      New Haven, CT
                    </p>
                  </div>
                </div>
              </div>
            </div>

            {/* Contact Form */}
            <div>
              <form className="space-y-4" onSubmit={event => {
                event.preventDefault();
                const form = new FormData(event.currentTarget);
                const message = String(form.get('message')) + '\n\n' + String(form.get('name')) + ' · ' + String(form.get('email'));
                window.location.href = 'mailto:support@aurora-nav.com?subject=AURORA-NAV&body=' + encodeURIComponent(message);
              }}>
                <p className="text-ink-muted text-sm">Review and send your message in your email app.</p>
                <div>
                  <label htmlFor="name" className="block text-sm font-medium text-ink-body mb-1">
                    Name
                  </label>
                  <input
                    type="text"
                    id="name"
                    name="name" required
                    placeholder="Your Name"
                    className="w-full px-4 py-3 rounded-lg border border-rule bg-surface text-ink placeholder:text-ink-faint focus:ring-2 focus:ring-accent focus:border-transparent transition-colors"
                  />
                </div>

                <div>
                  <label htmlFor="email" className="block text-sm font-medium text-ink-body mb-1">
                    Email
                  </label>
                  <input
                    type="email"
                    id="email"
                    name="email" required
                    placeholder="your@email.com"
                    className="w-full px-4 py-3 rounded-lg border border-rule bg-surface text-ink placeholder:text-ink-faint focus:ring-2 focus:ring-accent focus:border-transparent transition-colors"
                  />
                </div>

                <div>
                  <label htmlFor="message" className="block text-sm font-medium text-ink-body mb-1">
                    Message
                  </label>
                  <textarea
                    id="message"
                    name="message" required
                    rows={4}
                    placeholder="Your message..."
                    className="w-full px-4 py-3 rounded-lg border border-rule bg-surface text-ink placeholder:text-ink-faint focus:ring-2 focus:ring-accent focus:border-transparent transition-colors resize-none"
                  ></textarea>
                </div>

                <Button type="submit" className="w-full bg-accent hover:bg-accent-hover text-white py-3">
                  Open email draft
                  <svg className="w-5 h-5 ml-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 19l9 2-9-18-9 18 9-2zm0 0v-8" />
                  </svg>
                </Button>
              </form>
            </div>
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer className="bg-surface text-white">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-12">
          <div className="grid grid-cols-1 md:grid-cols-4 gap-8">
            {/* Brand */}
            <div className="col-span-1 md:col-span-2">
              <div className="flex items-center space-x-3 mb-4">
                <div className="w-10 h-10 bg-ink rounded-lg flex items-center justify-center">
                  <svg className="w-6 h-6 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 10V3L4 14h7v7l9-11h-7z" />
                  </svg>
                </div>
                <span className="text-xl font-bold">AURORA-NAV</span>
              </div>
              <p className="text-ink-muted text-sm max-w-md mb-4">
                Advanced Multi-Sensor Fusion Framework for Autonomous Underwater Vehicle Navigation and Communications.
                Enterprise-grade simulation platform for AUV development and mission planning.
              </p>
              <div className="flex space-x-4">
                <a href={repository} target="_blank" rel="noopener noreferrer" className="text-ink-muted hover:text-white transition-colors">
                  <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 24 24">
                    <path fillRule="evenodd" clipRule="evenodd" d="M12 2C6.477 2 2 6.484 2 12.017c0 4.425 2.865 8.18 6.839 9.504.5.092.682-.217.682-.483 0-.237-.008-.868-.013-1.703-2.782.605-3.369-1.343-3.369-1.343-.454-1.158-1.11-1.466-1.11-1.466-.908-.62.069-.608.069-.608 1.003.07 1.531 1.032 1.531 1.032.892 1.53 2.341 1.088 2.91.832.092-.647.35-1.088.636-1.338-2.22-.253-4.555-1.113-4.555-4.951 0-1.093.39-1.988 1.029-2.688-.103-.253-.446-1.272.098-2.65 0 0 .84-.27 2.75 1.026A9.564 9.564 0 0112 6.844c.85.004 1.705.115 2.504.337 1.909-1.296 2.747-1.027 2.747-1.027.546 1.379.202 2.398.1 2.651.64.7 1.028 1.595 1.028 2.688 0 3.848-2.339 4.695-4.566 4.943.359.309.678.92.678 1.855 0 1.338-.012 2.419-.012 2.747 0 .268.18.58.688.482A10.019 10.019 0 0022 12.017C22 6.484 17.522 2 12 2z" />
                  </svg>
                </a>
                <a href={api + '/api/v1/docs'} target="_blank" rel="noopener noreferrer" className="text-ink-muted hover:text-white transition-colors">
                  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                  </svg>
                </a>
              </div>
            </div>

            {/* Simulations */}
            <div>
              <h4 className="text-sm font-semibold uppercase tracking-wider text-ink-muted mb-4">Simulations</h4>
              <ul className="space-y-2">
                <li><Link href="/simulations/nav" className="text-ink-muted hover:text-white text-sm transition-colors">Navigation</Link></li>
                <li><Link href="/simulations/comms" className="text-ink-muted hover:text-white text-sm transition-colors">Communications</Link></li>
                <li><Link href="/simulations/ml" className="text-ink-muted hover:text-white text-sm transition-colors">Machine Learning</Link></li>
                <li><Link href="/mission-config" className="text-ink-muted hover:text-white text-sm transition-colors">Mission Config</Link></li>
              </ul>
            </div>

            {/* Resources */}
            <div>
              <h4 className="text-sm font-semibold uppercase tracking-wider text-ink-muted mb-4">Resources</h4>
              <ul className="space-y-2">
                <li><a href={api + '/api/v1/docs'} target="_blank" rel="noopener noreferrer" className="text-ink-muted hover:text-white text-sm transition-colors">API Documentation</a></li>
                <li><Link href="/orgs" className="text-ink-muted hover:text-white text-sm transition-colors">Dashboard</Link></li>
                <li><Link href="/login" className="text-ink-muted hover:text-white text-sm transition-colors">Sign In</Link></li>
                <li><Link href="/signup" className="text-ink-muted hover:text-white text-sm transition-colors">Create Account</Link></li>
              </ul>
            </div>
          </div>

          {/* Bottom bar */}
          <div className="border-t border-rule mt-8 pt-8 flex flex-col md:flex-row justify-between items-center">
            {/* suppressHydrationWarning: the year is baked in at prerender
                time and recomputed on the client, so the two differ across
                a year boundary (React #418 every January otherwise). */}
            <p className="text-ink-muted text-sm" suppressHydrationWarning>
              &copy; {new Date().getFullYear()} AURORA-NAV. All rights reserved.
            </p>
            <div className="flex items-center space-x-6 mt-4 md:mt-0">
              <a href={api + '/health'} className="text-ink-muted text-xs hover:underline">Service health</a>
              <Link href="/geoantilles" className="text-ink-muted text-xs hover:underline">GeoAntilles</Link>
            </div>
          </div>
        </div>
      </footer>
    </div>
  );
}
