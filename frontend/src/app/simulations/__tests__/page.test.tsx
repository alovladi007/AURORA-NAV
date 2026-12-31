import { render, screen } from '@testing-library/react'
import SimulationsPage from '../page'

describe('Simulations Overview Page', () => {
  it('renders page title and description', () => {
    render(<SimulationsPage />)

    expect(screen.getByText('Interactive Simulations')).toBeInTheDocument()
    expect(
      screen.getByText(/Explore navigation, communications and machine learning/)
    ).toBeInTheDocument()
  })

  it('renders all three simulation categories', () => {
    render(<SimulationsPage />)

    expect(screen.getByText('Navigation')).toBeInTheDocument()
    expect(screen.getByText('Communications')).toBeInTheDocument()
    expect(screen.getByText('Machine Learning')).toBeInTheDocument()
  })

  it('shows correct simulation counts for each category', () => {
    render(<SimulationsPage />)

    expect(screen.getByText('8 simulations')).toBeInTheDocument()
    expect(screen.getByText('11 simulations')).toBeInTheDocument()
    expect(screen.getByText('5 research labs')).toBeInTheDocument()
  })

  it('renders navigation category description', () => {
    render(<SimulationsPage />)

    expect(
      screen.getByText(/Multi-sensor fusion for AUV navigation in GPS-denied/)
    ).toBeInTheDocument()
  })

  it('renders communications category description', () => {
    render(<SimulationsPage />)

    expect(
      screen.getByText(/Underwater acoustic communications with adaptive modulation/)
    ).toBeInTheDocument()
  })

  it('renders machine learning category description', () => {
    render(<SimulationsPage />)

    expect(
      screen.getByText(/Buoy forecasts, Ocean AI and three synthetic vehicle experiments/)
    ).toBeInTheDocument()
  })

  it('has one accessible link per category without nested buttons', () => {
    render(<SimulationsPage />)

    const links = screen.getAllByRole('link', {name: /^Explore /})
    expect(links).toHaveLength(3)
    for (const link of links) expect(link.querySelector('button')).toBeNull()
  })

  it('links to correct category pages', () => {
    render(<SimulationsPage />)

    const navLink = screen.getByText('Explore Navigation')
    expect(navLink.closest('a')).toHaveAttribute('href', '/simulations/nav')

    const commsLink = screen.getByText('Explore Communications')
    expect(commsLink.closest('a')).toHaveAttribute('href', '/simulations/comms')

    const mlLink = screen.getByText('Explore Machine Learning')
    expect(mlLink.closest('a')).toHaveAttribute('href', '/simulations/ml')
  })

  it('renders getting started section', () => {
    render(<SimulationsPage />)

    expect(screen.getByText('Getting Started')).toBeInTheDocument()
    expect(screen.getByText('Running Simulations')).toBeInTheDocument()
    expect(screen.getByText('Technical Requirements')).toBeInTheDocument()
  })

  it('distinguishes measured archives from synthetic vehicle experiments', () => {
    render(<SimulationsPage />)
    expect(screen.getByRole('link', {name: /Open GeoAntilles/})).toHaveAttribute('href', '/geoantilles')
    expect(screen.getByText(/can run without TensorFlow/)).toBeInTheDocument()
    expect(screen.getByText(/default port 8000/)).toBeInTheDocument()
    expect(screen.getByText(/use controlled scenarios/)).toBeInTheDocument()
  })
})
