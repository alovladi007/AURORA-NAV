import { render, screen } from '@testing-library/react'
import SimulationsPage from '../page'

// Mock Next.js Link component
jest.mock('next/link', () => {
  return ({ children, href }: any) => {
    return <a href={href}>{children}</a>
  }
})

describe('Simulations Overview Page', () => {
  it('renders page title and description', () => {
    render(<SimulationsPage />)

    expect(screen.getByText('Interactive Simulations')).toBeInTheDocument()
    expect(
      screen.getByText(/Explore comprehensive simulations for autonomous underwater vehicle/)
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

    // Navigation: 4/8 available
    expect(screen.getByText(/4\/8 Available/)).toBeInTheDocument()

    // Communications: 4/12 available
    expect(screen.getByText(/4\/12 Available/)).toBeInTheDocument()

    // Machine Learning: 3/3 available
    expect(screen.getByText(/3\/3 Available/)).toBeInTheDocument()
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
      screen.getByText(/AI-enhanced navigation, anomaly detection, and channel prediction/)
    ).toBeInTheDocument()
  })

  it('has explore buttons for all categories', () => {
    render(<SimulationsPage />)

    const exploreButtons = screen.getAllByText(/Explore/)
    expect(exploreButtons).toHaveLength(3)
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

  it('shows all simulation categories with icons', () => {
    render(<SimulationsPage />)

    // Check for emoji icons
    expect(screen.getByText('🧭')).toBeInTheDocument() // Navigation
    expect(screen.getByText('📡')).toBeInTheDocument() // Communications
    expect(screen.getByText('🤖')).toBeInTheDocument() // Machine Learning
  })
})
