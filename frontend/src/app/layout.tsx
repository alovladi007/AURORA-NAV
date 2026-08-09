/**
 * Root layout component.
 * Wraps all pages with providers, global styles, and navigation.
 */
import type { Metadata } from 'next';
import './globals.css';
import { AuthProvider } from '@/lib/auth-context';
import { QueryProvider } from '@/components/QueryProvider';
import { ErrorBoundary } from '@/components/ErrorBoundary';
import MainNav from '@/components/MainNav';

export const metadata: Metadata = {
  title: {
    default: 'AURORA-NAV · ATLAS',
    template: '%s — AURORA-NAV · ATLAS',
  },
  description:
    'Mission simulation and navigation analysis for autonomous underwater vehicles. An ATLAS Robotics & Sensors product.',
};

const MARKETING_URL =
  'https://alovladi007.github.io/ATLAS-Advanced-Technology-Labs-for-Applied-Sciences/platform/';

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body className="bg-paper min-h-screen font-sans">
        <ErrorBoundary>
          <QueryProvider>
            <AuthProvider>
              <MainNav />
              <main className="min-h-[calc(100vh-64px)]">
                {children}
              </main>
              <footer className="border-t border-rule bg-paper-alt">
                <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-5 flex flex-col sm:flex-row items-center justify-between gap-2">
                  <p className="text-sm text-ink-muted">
                    AURORA-NAV —{' '}
                    <a
                      href={MARKETING_URL}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-ink-body underline underline-offset-2 hover:text-accent"
                    >
                      An ATLAS Robotics &amp; Sensors product
                    </a>
                  </p>
                  <p className="eyebrow">A subdivision of ATLAS Corporation</p>
                </div>
              </footer>
            </AuthProvider>
          </QueryProvider>
        </ErrorBoundary>
      </body>
    </html>
  );
}
