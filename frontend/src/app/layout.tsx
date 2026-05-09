/**
 * Root layout component.
 * Wraps all pages with providers, global styles, and navigation.
 */
import type { Metadata } from 'next';
import { Inter } from 'next/font/google';
import './globals.css';
import { AuthProvider } from '@/lib/auth-context';
import { QueryProvider } from '@/components/QueryProvider';
import { ErrorBoundary } from '@/components/ErrorBoundary';
import MainNav from '@/components/MainNav';

const inter = Inter({ subsets: ['latin'] });

export const metadata: Metadata = {
  title: 'AURORA-NAV Enterprise',
  description: 'Advanced Multi-Sensor Fusion Framework for Autonomous Underwater Vehicles',
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body className={`${inter.className} bg-slate-50 dark:bg-slate-900 min-h-screen`}>
        <ErrorBoundary>
          <QueryProvider>
            <AuthProvider>
              <MainNav />
              <main className="min-h-[calc(100vh-64px)]">
                {children}
              </main>
            </AuthProvider>
          </QueryProvider>
        </ErrorBoundary>
      </body>
    </html>
  );
}
