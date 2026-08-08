/**
 * Home page - Landing page showcasing all AURORA-NAV features.
 */
'use client';

import Link from 'next/link';
import { useAuth } from '@/lib/auth-context';
import { Button } from '@/components/ui/button';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';

export default function HomePage() {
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
      color: 'from-blue-500 to-cyan-500',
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
      color: 'from-green-500 to-emerald-500',
      stats: '11 simulation types',
    },
    {
      title: 'Machine Learning',
      description: 'AI-powered channel prediction, INS error correction, and real-time anomaly detection.',
      icon: (
        <svg className="w-8 h-8" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M9.75 17L9 20l-1 1h8l-1-1-.75-3M3 13h18M5 17h14a2 2 0 002-2V5a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" />
        </svg>
      ),
      href: '/simulations/ml',
      color: 'from-purple-500 to-pink-500',
      stats: '3 simulation types',
    },
    {
      title: 'Enterprise Dashboard',
      description: 'Manage organizations, projects, missions, and simulation runs with full analytics.',
      icon: (
        <svg className="w-8 h-8" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M4 6a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2H6a2 2 0 01-2-2V6zM14 6a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2h-2a2 2 0 01-2-2V6zM4 16a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2H6a2 2 0 01-2-2v-2zM14 16a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2h-2a2 2 0 01-2-2v-2z" />
        </svg>
      ),
      href: '/orgs',
      color: 'from-orange-500 to-red-500',
      stats: 'Full management suite',
    },
  ];

  const capabilities = [
    { label: 'Sensor Types', value: '8+', desc: 'IMU, DVL, LBL, USBL, Pressure, GPS, TAN, Compass' },
    { label: 'Simulation Types', value: '22+', desc: 'Navigation, Communications, ML predictions' },
    { label: 'CEP Accuracy', value: '<0.5%', desc: 'With multi-sensor EKF fusion' },
    { label: 'Data Rate', value: '100 kbps', desc: 'Acoustic communications bandwidth' },
  ];

  return (
    <div className="min-h-screen">
      {/* Hero Section */}
      <section className="relative bg-gradient-to-br from-slate-900 via-blue-900 to-slate-900 text-white overflow-hidden">
        <div className="absolute inset-0 bg-[url('/grid.svg')] opacity-20"></div>
        <div className="absolute inset-0">
          <div className="absolute top-20 left-10 w-72 h-72 bg-blue-500 rounded-full mix-blend-multiply filter blur-3xl opacity-20 animate-pulse"></div>
          <div className="absolute bottom-20 right-10 w-72 h-72 bg-purple-500 rounded-full mix-blend-multiply filter blur-3xl opacity-20 animate-pulse delay-1000"></div>
        </div>

        <div className="relative max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-24 lg:py-32">
          <div className="text-center">
            <div className="inline-flex items-center px-4 py-2 bg-blue-500/20 rounded-full border border-blue-500/30 mb-8">
              <span className="text-blue-300 text-sm font-medium">Enterprise AUV Simulation Platform</span>
            </div>

            <h1 className="text-4xl md:text-6xl font-bold mb-6 bg-clip-text text-transparent bg-gradient-to-r from-white via-blue-200 to-cyan-200">
              AURORA-NAV
            </h1>

            <p className="text-xl md:text-2xl text-slate-300 max-w-3xl mx-auto mb-8">
              Advanced Multi-Sensor Fusion Framework for Autonomous Underwater Vehicle
              Navigation and Communications
            </p>

            <div className="flex flex-wrap justify-center gap-4">
              <Link href="/simulations">
                <Button size="lg" className="bg-blue-600 hover:bg-blue-700 text-white px-8">
                  Explore Simulations
                  <svg className="w-5 h-5 ml-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 7l5 5m0 0l-5 5m5-5H6" />
                  </svg>
                </Button>
              </Link>
              {isAuthenticated ? (
                <Link href="/orgs">
                  <Button size="lg" variant="outline" className="border-slate-500 text-white hover:bg-slate-800 px-8">
                    Go to Dashboard
                  </Button>
                </Link>
              ) : (
                <Link href="/signup">
                  <Button size="lg" variant="outline" className="border-slate-500 text-white hover:bg-slate-800 px-8">
                    Get Started Free
                  </Button>
                </Link>
              )}
            </div>

            {isAuthenticated && (
              <p className="mt-6 text-slate-400">
                Welcome back, <span className="text-blue-300">{user?.first_name || user?.email}</span>!
              </p>
            )}
          </div>
        </div>
      </section>

      {/* Stats Section */}
      <section className="bg-white dark:bg-slate-800 border-b border-slate-200 dark:border-slate-700">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-8">
            {capabilities.map((cap, idx) => (
              <div key={idx} className="text-center">
                <div className="text-3xl font-bold text-blue-600 dark:text-blue-400">{cap.value}</div>
                <div className="text-sm font-medium text-slate-900 dark:text-white">{cap.label}</div>
                <div className="text-xs text-slate-500 dark:text-slate-400">{cap.desc}</div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Features Section */}
      <section className="py-16 bg-slate-50 dark:bg-slate-900">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="text-center mb-12">
            <h2 className="text-3xl font-bold text-slate-900 dark:text-white mb-4">
              Complete AUV Simulation Platform
            </h2>
            <p className="text-slate-600 dark:text-slate-400 max-w-2xl mx-auto">
              From sensor-level simulations to enterprise project management, AURORA-NAV provides
              everything you need for underwater vehicle development.
            </p>
          </div>

          <div className="grid md:grid-cols-2 lg:grid-cols-4 gap-6">
            {features.map((feature) => {
              const isLocked = feature.requiresAuth && !isAuthenticated;

              return (
                <Card
                  key={feature.href}
                  className={`relative overflow-hidden transition-all hover:shadow-lg ${
                    isLocked ? 'opacity-75' : ''
                  }`}
                >
                  <div className={`absolute top-0 left-0 right-0 h-1 bg-gradient-to-r ${feature.color}`}></div>
                  <CardHeader>
                    <div className={`w-14 h-14 rounded-xl bg-gradient-to-br ${feature.color} flex items-center justify-center text-white mb-4`}>
                      {feature.icon}
                    </div>
                    <CardTitle className="text-lg flex items-center gap-2">
                      {feature.title}
                      {isLocked && (
                        <svg className="w-4 h-4 text-slate-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z" />
                        </svg>
                      )}
                    </CardTitle>
                    <CardDescription>{feature.description}</CardDescription>
                  </CardHeader>
                  <CardContent>
                    <div className="flex items-center justify-between">
                      <span className="text-sm text-slate-500">{feature.stats}</span>
                      {isLocked ? (
                        <Link href="/login">
                          <Button variant="ghost" size="sm" className="text-blue-600">
                            Sign in to access
                          </Button>
                        </Link>
                      ) : (
                        <Link href={feature.href}>
                          <Button variant="ghost" size="sm" className="text-blue-600">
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
      <section className="py-16 bg-white dark:bg-slate-800">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="grid md:grid-cols-2 gap-8">
            {/* Simulation Categories */}
            <div>
              <h3 className="text-xl font-bold text-slate-900 dark:text-white mb-6">Quick Access</h3>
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
                    className="flex items-center justify-between p-3 bg-slate-50 dark:bg-slate-700 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-600 transition-colors"
                  >
                    <span className="text-slate-900 dark:text-white">{item.label}</span>
                    <span className="text-xs px-2 py-1 bg-blue-100 dark:bg-blue-900 text-blue-700 dark:text-blue-300 rounded">
                      {item.tag}
                    </span>
                  </Link>
                ))}
              </div>
            </div>

            {/* API & Docs */}
            <div>
              <h3 className="text-xl font-bold text-slate-900 dark:text-white mb-6">Resources</h3>
              <div className="space-y-4">
                <a
                  href="http://localhost:5002/api/v1/docs"
                  target="_blank"
                  rel="noopener noreferrer"
                  className="block p-4 bg-slate-50 dark:bg-slate-700 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-600 transition-colors"
                >
                  <div className="flex items-center gap-3">
                    <div className="w-10 h-10 bg-green-100 dark:bg-green-900 rounded-lg flex items-center justify-center">
                      <svg className="w-5 h-5 text-green-600 dark:text-green-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                      </svg>
                    </div>
                    <div>
                      <div className="font-medium text-slate-900 dark:text-white">API Documentation</div>
                      <div className="text-sm text-slate-500">Swagger/OpenAPI interactive docs</div>
                    </div>
                  </div>
                </a>

                <div className="p-4 bg-gradient-to-r from-blue-50 to-purple-50 dark:from-blue-900/30 dark:to-purple-900/30 rounded-lg border border-blue-100 dark:border-blue-800">
                  <h4 className="font-medium text-slate-900 dark:text-white mb-2">System Status</h4>
                  <div className="space-y-2 text-sm">
                    <div className="flex items-center gap-2">
                      <div className="w-2 h-2 bg-green-500 rounded-full animate-pulse"></div>
                      <span className="text-slate-600 dark:text-slate-300">Backend API: Running on port 5002</span>
                    </div>
                    <div className="flex items-center gap-2">
                      <div className="w-2 h-2 bg-green-500 rounded-full animate-pulse"></div>
                      <span className="text-slate-600 dark:text-slate-300">Frontend: Running on port 5003</span>
                    </div>
                    <div className="flex items-center gap-2">
                      <div className="w-2 h-2 bg-green-500 rounded-full animate-pulse"></div>
                      <span className="text-slate-600 dark:text-slate-300">Database: PostgreSQL + PostGIS</span>
                    </div>
                  </div>
                </div>

                {!isAuthenticated && (
                  <div className="p-4 bg-slate-50 dark:bg-slate-700 rounded-lg">
                    <h4 className="font-medium text-slate-900 dark:text-white mb-2">Get Full Access</h4>
                    <p className="text-sm text-slate-600 dark:text-slate-300 mb-3">
                      Sign up to access project management, save simulations, and collaborate with your team.
                    </p>
                    <div className="flex gap-2">
                      <Link href="/signup">
                        <Button size="sm" className="bg-blue-600 hover:bg-blue-700">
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

      {/* Supported Hardware Section */}
      <section className="py-16 bg-slate-50 dark:bg-slate-900">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="text-center mb-12">
            <h2 className="text-3xl font-bold text-slate-900 dark:text-white mb-4">
              Supported Hardware
            </h2>
            <p className="text-slate-600 dark:text-slate-400 max-w-2xl mx-auto">
              AURORA-NAV supports industry-leading navigation and communication hardware for seamless transition from simulation to real-world AUV deployment.
            </p>
          </div>

          <div className="grid md:grid-cols-3 gap-6">
            {/* INS Card */}
            <Card className="relative overflow-hidden">
              <div className="absolute top-0 left-0 right-0 h-1 bg-gradient-to-r from-blue-500 to-cyan-500"></div>
              <CardHeader>
                <div className="w-14 h-14 rounded-xl bg-gradient-to-br from-blue-500 to-cyan-500 flex items-center justify-center text-white mb-4">
                  <svg className="w-8 h-8" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M9 20l-5.447-2.724A1 1 0 013 16.382V5.618a1 1 0 011.447-.894L9 7m0 13l6-3m-6 3V7m6 10l4.553 2.276A1 1 0 0021 18.382V7.618a1 1 0 00-.553-.894L15 4m0 13V4m0 0L9 7" />
                  </svg>
                </div>
                <CardTitle className="text-lg">Inertial Navigation Systems (INS)</CardTitle>
                <CardDescription>High-precision navigation sensors for GPS-denied environments</CardDescription>
              </CardHeader>
              <CardContent>
                <ul className="space-y-2">
                  <li className="flex items-center gap-2 text-sm text-slate-600 dark:text-slate-300">
                    <div className="w-2 h-2 bg-blue-500 rounded-full"></div>
                    iXblue PHINS
                  </li>
                  <li className="flex items-center gap-2 text-sm text-slate-600 dark:text-slate-300">
                    <div className="w-2 h-2 bg-blue-500 rounded-full"></div>
                    SBG Ellipse/Ekinox
                  </li>
                  <li className="flex items-center gap-2 text-sm text-slate-600 dark:text-slate-300">
                    <div className="w-2 h-2 bg-blue-500 rounded-full"></div>
                    KVH 1750 FOG
                  </li>
                </ul>
              </CardContent>
            </Card>

            {/* DVL Card */}
            <Card className="relative overflow-hidden">
              <div className="absolute top-0 left-0 right-0 h-1 bg-gradient-to-r from-green-500 to-emerald-500"></div>
              <CardHeader>
                <div className="w-14 h-14 rounded-xl bg-gradient-to-br from-green-500 to-emerald-500 flex items-center justify-center text-white mb-4">
                  <svg className="w-8 h-8" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M13 17h8m0 0V9m0 8l-8-8-4 4-6-6" />
                  </svg>
                </div>
                <CardTitle className="text-lg">Doppler Velocity Logs (DVL)</CardTitle>
                <CardDescription>Accurate velocity and altitude measurements</CardDescription>
              </CardHeader>
              <CardContent>
                <ul className="space-y-2">
                  <li className="flex items-center gap-2 text-sm text-slate-600 dark:text-slate-300">
                    <div className="w-2 h-2 bg-green-500 rounded-full"></div>
                    Teledyne RDI
                  </li>
                  <li className="flex items-center gap-2 text-sm text-slate-600 dark:text-slate-300">
                    <div className="w-2 h-2 bg-green-500 rounded-full"></div>
                    Nortek DVL1000
                  </li>
                  <li className="flex items-center gap-2 text-sm text-slate-600 dark:text-slate-300">
                    <div className="w-2 h-2 bg-green-500 rounded-full"></div>
                    LinkQuest NavQuest
                  </li>
                </ul>
              </CardContent>
            </Card>

            {/* Acoustic Modems Card */}
            <Card className="relative overflow-hidden">
              <div className="absolute top-0 left-0 right-0 h-1 bg-gradient-to-r from-purple-500 to-pink-500"></div>
              <CardHeader>
                <div className="w-14 h-14 rounded-xl bg-gradient-to-br from-purple-500 to-pink-500 flex items-center justify-center text-white mb-4">
                  <svg className="w-8 h-8" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M8.111 16.404a5.5 5.5 0 017.778 0M12 20h.01m-7.08-7.071c3.904-3.905 10.236-3.905 14.141 0M1.394 9.393c5.857-5.857 15.355-5.857 21.213 0" />
                  </svg>
                </div>
                <CardTitle className="text-lg">Acoustic Modems</CardTitle>
                <CardDescription>Underwater communication and positioning systems</CardDescription>
              </CardHeader>
              <CardContent>
                <ul className="space-y-2">
                  <li className="flex items-center gap-2 text-sm text-slate-600 dark:text-slate-300">
                    <div className="w-2 h-2 bg-purple-500 rounded-full"></div>
                    EvoLogics S2C
                  </li>
                  <li className="flex items-center gap-2 text-sm text-slate-600 dark:text-slate-300">
                    <div className="w-2 h-2 bg-purple-500 rounded-full"></div>
                    LinkQuest UWM
                  </li>
                  <li className="flex items-center gap-2 text-sm text-slate-600 dark:text-slate-300">
                    <div className="w-2 h-2 bg-purple-500 rounded-full"></div>
                    Teledyne Benthos
                  </li>
                </ul>
              </CardContent>
            </Card>
          </div>

          <div className="mt-8 text-center">
            <p className="text-sm text-slate-500 dark:text-slate-400">
              All hardware integrations support simulation, hardware, and hybrid operation modes.
            </p>
          </div>
        </div>
      </section>

      {/* Contact Section */}
      <section className="py-16 bg-white dark:bg-slate-800">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="text-center mb-12">
            <h2 className="text-3xl font-bold text-slate-900 dark:text-white mb-4">
              Get in Touch
            </h2>
            <p className="text-slate-600 dark:text-slate-400 max-w-2xl mx-auto">
              We&apos;d love to hear from you. Reach out anytime!
            </p>
          </div>

          <div className="grid md:grid-cols-2 gap-12">
            {/* Contact Information */}
            <div>
              <h3 className="text-xl font-bold text-slate-900 dark:text-white mb-6">Contact Information</h3>
              <div className="space-y-6">
                <div className="flex items-start gap-4">
                  <div className="w-12 h-12 bg-blue-100 dark:bg-blue-900 rounded-lg flex items-center justify-center flex-shrink-0">
                    <svg className="w-6 h-6 text-blue-600 dark:text-blue-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M3 8l7.89 5.26a2 2 0 002.22 0L21 8M5 19h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" />
                    </svg>
                  </div>
                  <div>
                    <h4 className="font-semibold text-slate-900 dark:text-white">Email</h4>
                    <a href="mailto:support@aurora-nav.com" className="text-blue-600 dark:text-blue-400 hover:underline">
                      support@aurora-nav.com
                    </a>
                  </div>
                </div>

                <div className="flex items-start gap-4">
                  <div className="w-12 h-12 bg-green-100 dark:bg-green-900 rounded-lg flex items-center justify-center flex-shrink-0">
                    <svg className="w-6 h-6 text-green-600 dark:text-green-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M3 5a2 2 0 012-2h3.28a1 1 0 01.948.684l1.498 4.493a1 1 0 01-.502 1.21l-2.257 1.13a11.042 11.042 0 005.516 5.516l1.13-2.257a1 1 0 011.21-.502l4.493 1.498a1 1 0 01.684.949V19a2 2 0 01-2 2h-1C9.716 21 3 14.284 3 6V5z" />
                    </svg>
                  </div>
                  <div>
                    <h4 className="font-semibold text-slate-900 dark:text-white">Phone</h4>
                    <a href="tel:+2038640986" className="text-slate-600 dark:text-slate-300 hover:text-blue-600 dark:hover:text-blue-400">
                      +2038640986
                    </a>
                  </div>
                </div>

                <div className="flex items-start gap-4">
                  <div className="w-12 h-12 bg-purple-100 dark:bg-purple-900 rounded-lg flex items-center justify-center flex-shrink-0">
                    <svg className="w-6 h-6 text-purple-600 dark:text-purple-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M17.657 16.657L13.414 20.9a1.998 1.998 0 01-2.827 0l-4.244-4.243a8 8 0 1111.314 0z" />
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 11a3 3 0 11-6 0 3 3 0 016 0z" />
                    </svg>
                  </div>
                  <div>
                    <h4 className="font-semibold text-slate-900 dark:text-white">Address</h4>
                    <p className="text-slate-600 dark:text-slate-300">
                      New Haven, CT
                    </p>
                  </div>
                </div>
              </div>
            </div>

            {/* Contact Form */}
            <div>
              <form className="space-y-4">
                <div>
                  <label htmlFor="name" className="block text-sm font-medium text-slate-700 dark:text-slate-300 mb-1">
                    Name
                  </label>
                  <input
                    type="text"
                    id="name"
                    name="name"
                    placeholder="Your Name"
                    className="w-full px-4 py-3 rounded-lg border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-800 text-slate-900 dark:text-white placeholder-slate-400 focus:ring-2 focus:ring-blue-500 focus:border-transparent transition-colors"
                  />
                </div>

                <div>
                  <label htmlFor="email" className="block text-sm font-medium text-slate-700 dark:text-slate-300 mb-1">
                    Email
                  </label>
                  <input
                    type="email"
                    id="email"
                    name="email"
                    placeholder="your@email.com"
                    className="w-full px-4 py-3 rounded-lg border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-800 text-slate-900 dark:text-white placeholder-slate-400 focus:ring-2 focus:ring-blue-500 focus:border-transparent transition-colors"
                  />
                </div>

                <div>
                  <label htmlFor="message" className="block text-sm font-medium text-slate-700 dark:text-slate-300 mb-1">
                    Message
                  </label>
                  <textarea
                    id="message"
                    name="message"
                    rows={4}
                    placeholder="Your message..."
                    className="w-full px-4 py-3 rounded-lg border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-800 text-slate-900 dark:text-white placeholder-slate-400 focus:ring-2 focus:ring-blue-500 focus:border-transparent transition-colors resize-none"
                  ></textarea>
                </div>

                <Button type="submit" className="w-full bg-blue-600 hover:bg-blue-700 text-white py-3">
                  Send Message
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
      <footer className="bg-slate-900 text-white">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-12">
          <div className="grid grid-cols-1 md:grid-cols-4 gap-8">
            {/* Brand */}
            <div className="col-span-1 md:col-span-2">
              <div className="flex items-center space-x-3 mb-4">
                <div className="w-10 h-10 bg-gradient-to-br from-blue-500 to-cyan-400 rounded-lg flex items-center justify-center">
                  <svg className="w-6 h-6 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 10V3L4 14h7v7l9-11h-7z" />
                  </svg>
                </div>
                <span className="text-xl font-bold">AURORA-NAV</span>
              </div>
              <p className="text-slate-400 text-sm max-w-md mb-4">
                Advanced Multi-Sensor Fusion Framework for Autonomous Underwater Vehicle Navigation and Communications.
                Enterprise-grade simulation platform for AUV development and mission planning.
              </p>
              <div className="flex space-x-4">
                <a href="https://github.com" target="_blank" rel="noopener noreferrer" className="text-slate-400 hover:text-white transition-colors">
                  <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 24 24">
                    <path fillRule="evenodd" clipRule="evenodd" d="M12 2C6.477 2 2 6.484 2 12.017c0 4.425 2.865 8.18 6.839 9.504.5.092.682-.217.682-.483 0-.237-.008-.868-.013-1.703-2.782.605-3.369-1.343-3.369-1.343-.454-1.158-1.11-1.466-1.11-1.466-.908-.62.069-.608.069-.608 1.003.07 1.531 1.032 1.531 1.032.892 1.53 2.341 1.088 2.91.832.092-.647.35-1.088.636-1.338-2.22-.253-4.555-1.113-4.555-4.951 0-1.093.39-1.988 1.029-2.688-.103-.253-.446-1.272.098-2.65 0 0 .84-.27 2.75 1.026A9.564 9.564 0 0112 6.844c.85.004 1.705.115 2.504.337 1.909-1.296 2.747-1.027 2.747-1.027.546 1.379.202 2.398.1 2.651.64.7 1.028 1.595 1.028 2.688 0 3.848-2.339 4.695-4.566 4.943.359.309.678.92.678 1.855 0 1.338-.012 2.419-.012 2.747 0 .268.18.58.688.482A10.019 10.019 0 0022 12.017C22 6.484 17.522 2 12 2z" />
                  </svg>
                </a>
                <a href="http://localhost:5002/api/v1/docs" target="_blank" rel="noopener noreferrer" className="text-slate-400 hover:text-white transition-colors">
                  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                  </svg>
                </a>
              </div>
            </div>

            {/* Simulations */}
            <div>
              <h4 className="text-sm font-semibold uppercase tracking-wider text-slate-300 mb-4">Simulations</h4>
              <ul className="space-y-2">
                <li><Link href="/simulations/nav" className="text-slate-400 hover:text-white text-sm transition-colors">Navigation</Link></li>
                <li><Link href="/simulations/comms" className="text-slate-400 hover:text-white text-sm transition-colors">Communications</Link></li>
                <li><Link href="/simulations/ml" className="text-slate-400 hover:text-white text-sm transition-colors">Machine Learning</Link></li>
                <li><Link href="/mission-config" className="text-slate-400 hover:text-white text-sm transition-colors">Mission Config</Link></li>
              </ul>
            </div>

            {/* Resources */}
            <div>
              <h4 className="text-sm font-semibold uppercase tracking-wider text-slate-300 mb-4">Resources</h4>
              <ul className="space-y-2">
                <li><a href="http://localhost:5002/api/v1/docs" target="_blank" rel="noopener noreferrer" className="text-slate-400 hover:text-white text-sm transition-colors">API Documentation</a></li>
                <li><Link href="/orgs" className="text-slate-400 hover:text-white text-sm transition-colors">Dashboard</Link></li>
                <li><Link href="/login" className="text-slate-400 hover:text-white text-sm transition-colors">Sign In</Link></li>
                <li><Link href="/signup" className="text-slate-400 hover:text-white text-sm transition-colors">Create Account</Link></li>
              </ul>
            </div>
          </div>

          {/* Bottom bar */}
          <div className="border-t border-slate-800 mt-8 pt-8 flex flex-col md:flex-row justify-between items-center">
            <p className="text-slate-500 text-sm">
              &copy; {new Date().getFullYear()} AURORA-NAV. All rights reserved.
            </p>
            <div className="flex items-center space-x-6 mt-4 md:mt-0">
              <span className="text-slate-500 text-xs">
                Backend: <span className="text-green-400">localhost:5002</span>
              </span>
              <span className="text-slate-500 text-xs">
                Frontend: <span className="text-green-400">localhost:5003</span>
              </span>
            </div>
          </div>
        </div>
      </footer>
    </div>
  );
}
