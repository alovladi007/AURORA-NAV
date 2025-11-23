import { render, screen } from '@testing-library/react'
import DemosPage from '../page'

// Mock Next.js Link component
jest.mock('next/link', () => {
  return ({ children, href }: any) => {
    return <a href={href}>{children}</a>
  }
})

describe('Demos Overview Page', () => {
  it('renders page title and description', () => {
    render(<DemosPage />)

    expect(screen.getByText('Interactive Demos')).toBeInTheDocument()
    expect(
      screen.getByText(/Explore comprehensive simulations for autonomous underwater vehicle/)
    ).toBeInTheDocument()
  })

  it('renders all three demo categories', () => {
    render(<DemosPage />)

    expect(screen.getByText('Navigation')).toBeInTheDocument()
    expect(screen.getByText('Communications')).toBeInTheDocument()
    expect(screen.getByText('Machine Learning')).toBeInTheDocument()
  })

  it('shows correct demo counts for each category', () => {
    render(<DemosPage />)

    // Navigation: 4/8 available (note: this may need updating based on actual completion)
    expect(screen.getByText(/8\/8 Available/)).toBeInTheDocument()

    // Communications: 4/12 available
    expect(screen.getByText(/11\/12 Available/)).toBeInTheDocument()

    // Machine Learning: 3/3 available
    expect(screen.getByText(/3\/3 Available/)).toBeInTheDocument()
  })

  it('renders navigation category description', () => {
    render(<DemosPage />)

    expect(
      screen.getByText(/Multi-sensor fusion for AUV navigation in GPS-denied/)
    ).toBeInTheDocument()
  })

  it('renders communications category description', () => {
    render(<DemosPage />)

    expect(
      screen.getByText(/Underwater acoustic communications with adaptive modulation/)
    ).toBeInTheDocument()
  })

  it('renders machine learning category description', () => {
    render(<DemosPage />)

    expect(
      screen.getByText(/AI-enhanced navigation, anomaly detection, and channel prediction/)
    ).toBeInTheDocument()
  })

  it('has explore buttons for all categories', () => {
    render(<DemosPage />)

    const exploreButtons = screen.getAllByText(/Explore/)
    expect(exploreButtons).toHaveLength(3)
  })

  it('links to correct category pages', () => {
    render(<DemosPage />)

    const navLink = screen.getByText('Explore Navigation')
    expect(navLink.closest('a')).toHaveAttribute('href', '/demos/nav')

    const commsLink = screen.getByText('Explore Communications')
    expect(commsLink.closest('a')).toHaveAttribute('href', '/demos/comms')

    const mlLink = screen.getByText('Explore Machine Learning')
    expect(mlLink.closest('a')).toHaveAttribute('href', '/demos/ml')
  })

  it('renders getting started section', () => {
    render(<DemosPage />)

    expect(screen.getByText('Getting Started')).toBeInTheDocument()
    expect(screen.getByText('Running Simulations')).toBeInTheDocument()
    expect(screen.getByText('Technical Requirements')).toBeInTheDocument()
  })

  it('shows all demo categories with icons', () => {
    render(<DemosPage />)

    // Check for emoji icons
    expect(screen.getByText('🧭')).toBeInTheDocument() // Navigation
    expect(screen.getByText('📡')).toBeInTheDocument() // Communications
    expect(screen.getByText('🤖')).toBeInTheDocument() // Machine Learning
  })
})
