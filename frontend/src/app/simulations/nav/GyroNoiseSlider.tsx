'use client';

import { Label } from '@/components/ui/label';
import { Slider } from '@/components/ui/slider';

// At 1 Hz the tactical preset's 0.01 deg/√hour gives about 2.91 µrad/s.
export const DEFAULT_GYRO_NOISE_RAD_S = 0.00000291;

export function GyroNoiseSlider({ value, onChange }: {
  value: number;
  onChange: (noise: number) => void;
}) {
  return (
    <>
      <Label>Gyro noise (rad/s) {value.toPrecision(3)}</Label>
      <Slider
        aria-label="Gyro noise in radians per second"
        value={[Math.log10(value)]}
        onValueChange={([exponent]) => onChange(Number((10 ** exponent).toPrecision(3)))}
        min={-7}
        max={Math.log10(0.05)}
        step={0.01}
      />
      <p className="text-sm text-muted-foreground">
        The scale is logarithmic. High noise can produce errors larger than the simulated distance.
      </p>
    </>
  );
}
