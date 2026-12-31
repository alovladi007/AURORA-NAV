import Link from 'next/link';
import { ArrowUpRight, AudioLines, Compass, Gauge, Waves, BookOpen } from 'lucide-react';

const studies = [
  {
    title: 'Buoy forecasting',
    href: '/geoantilles?view=buoys',
    Icon: Waves,
    description:
      'Pick a station and compare held-out hourly observations with persistence and a fitted regression. Inspect errors during the largest waves.',
  },
  {
    title: 'Ocean AI',
    href: '/geoantilles?view=library',
    Icon: BookOpen,
    description:
      'Trace an answer to an ocean science source, look up a measurement unit and explore the limits of the local language models.',
  },
];
const experiments = [
  {
    title: 'Channel prediction',
    href: '/simulations/ml/channel-prediction',
    Icon: AudioLines,
    description:
      'Change range and frequency. Compare ten acoustic samples with a short-horizon estimate based on recent readings.',
  },
  {
    title: 'INS correction',
    href: '/simulations/ml/ins-correction',
    Icon: Compass,
    description:
      'Inspect how elapsed time and a residual sensor bias change an inertial position estimate.',
  },
  {
    title: 'Anomaly detection',
    href: '/simulations/ml/anomaly-detection',
    Icon: Gauge,
    description:
      'Inject a pressure spike or loss of bottom lock. Identify which consistency checks respond and which faults go unseen.',
  },
];

export default function MLSimulationsPage() {
  return (
    <div className="container mx-auto max-w-6xl space-y-10 p-5 md:p-10">
      <div className="space-y-3">
        <p className="text-sm font-medium text-muted-foreground">AURORA-NAV / Research</p>
        <h1 className="text-3xl font-bold tracking-tight md:text-4xl">Machine learning labs</h1>
        <p className="max-w-2xl text-muted-foreground">
          Start with a measured record or a controlled experiment. Each lab identifies its inputs
          and the method used to produce its results.
        </p>
      </div>
      {[studies, experiments].map((group, index) => (
        <section className="space-y-4" key={group[0].href}>
          <h2 className="text-xl font-semibold">
            {index === 0 ? 'Observations and reference material' : 'Synthetic vehicle experiments'}
          </h2>
          <div className={index === 0 ? 'grid gap-4 md:grid-cols-2' : 'grid gap-4 md:grid-cols-3'}>
            {group.map(({ Icon, title, href, description }) => (
              <Link
                href={href}
                key={href}
                className="group rounded-xl border bg-card p-5 shadow-sm transition-colors hover:border-primary focus-visible:ring-2"
              >
                <div className="mb-6 flex items-center justify-between">
                  <Icon aria-hidden size={26} />
                  <ArrowUpRight aria-hidden size={20} />
                </div>
                <h3 className="font-semibold group-hover:underline">{title}</h3>
                <p className="mt-2 text-sm leading-6 text-muted-foreground">{description}</p>
              </Link>
            ))}
          </div>
        </section>
      ))}
      <aside className="space-y-2 rounded-xl border bg-muted/30 p-5 text-sm leading-6">
        <h2 className="font-semibold">Interpreting the vehicle experiments</h2>
        <p>
          The vehicle API uses analytical baselines by default. A trained model must be loaded
          separately to run neural inference. Optional training jobs use synthetic examples and save
          their results privately. Running a job leaves the active predictor unchanged.
        </p>
        <p>
          Use the experiments for comparison and teaching. They have no field accuracy or navigation
          safety guarantee.
        </p>
      </aside>
    </div>
  );
}
