import { render, screen } from '@testing-library/react'
import { Card, CardHeader, CardTitle, CardDescription, CardContent, CardFooter } from '../card'

describe('Card Components', () => {
  it('renders Card component', () => {
    render(<Card data-testid="card">Card content</Card>)
    expect(screen.getByTestId('card')).toBeInTheDocument()
  })

  it('renders CardHeader with title and description', () => {
    render(
      <Card>
        <CardHeader>
          <CardTitle>Test Title</CardTitle>
          <CardDescription>Test Description</CardDescription>
        </CardHeader>
      </Card>
    )

    expect(screen.getByText('Test Title')).toBeInTheDocument()
    expect(screen.getByText('Test Description')).toBeInTheDocument()
  })

  it('renders CardContent', () => {
    render(
      <Card>
        <CardContent>Content goes here</CardContent>
      </Card>
    )

    expect(screen.getByText('Content goes here')).toBeInTheDocument()
  })

  it('renders CardFooter', () => {
    render(
      <Card>
        <CardFooter>Footer content</CardFooter>
      </Card>
    )

    expect(screen.getByText('Footer content')).toBeInTheDocument()
  })

  it('renders complete card structure', () => {
    render(
      <Card>
        <CardHeader>
          <CardTitle>Navigation Simulation</CardTitle>
          <CardDescription>INS drift simulation</CardDescription>
        </CardHeader>
        <CardContent>
          <p>Simulate inertial navigation system drift</p>
        </CardContent>
        <CardFooter>
          <button>Run Simulation</button>
        </CardFooter>
      </Card>
    )

    expect(screen.getByText('Navigation Simulation')).toBeInTheDocument()
    expect(screen.getByText('INS drift simulation')).toBeInTheDocument()
    expect(screen.getByText('Simulate inertial navigation system drift')).toBeInTheDocument()
    expect(screen.getByText('Run Simulation')).toBeInTheDocument()
  })

  it('applies custom className to Card', () => {
    render(<Card className="custom-class" data-testid="card">Content</Card>)
    expect(screen.getByTestId('card')).toHaveClass('custom-class')
  })
})
