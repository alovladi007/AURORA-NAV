import { fireEvent, render, screen } from '@testing-library/react';
import { BLUE, Chart } from '../chart';

const series = {
  title: 'July pressure',
  unit: 'hPa',
  labels: ['1950', '1951', '1952', '1953'],
  lines: [{ name: 'Pressure', color: BLUE, values: [1014, null, 1013, 1012] }],
};

describe('Historical chart', () => {
  it('breaks the trace at unavailable years and identifies the gap when inspected', () => {
    const { container } = render(<Chart {...series} focus={1} />);
    const path = container.querySelector('svg g path')?.getAttribute('d');
    expect(path?.match(/[ML]/g)).toEqual(['M', 'M', 'L']);
    expect(container.querySelector('figcaption')).toHaveTextContent('1951');
    expect(screen.getByText('—')).toBeInTheDocument();
  });

  it('follows an external selection after keyboard inspection without losing focus', () => {
    const onSelect = jest.fn();
    const { rerender } = render(<Chart {...series} focus={0} onSelect={onSelect} />);
    const slider = screen.getByRole('slider', { name: 'Inspect July pressure' });
    slider.focus();
    fireEvent.change(slider, { target: { value: '2' } });
    expect(onSelect).toHaveBeenLastCalledWith(2);
    expect(slider).toHaveValue('2');
    rerender(<Chart {...series} focus={3} onSelect={onSelect} />);
    expect(slider).toHaveValue('3');
    expect(slider).toHaveFocus();
    expect(screen.getByText('1012.0 hPa')).toBeInTheDocument();
  });

  it('shows an explicit empty state when there are no observations', () => {
    render(<Chart {...series} lines={[{ ...series.lines[0], values: [null, null, null, null] }]} />);
    expect(screen.queryByRole('slider')).toBeNull();
    expect(screen.getByText(/No observations for july pressure/)).toBeInTheDocument();
  });
});
