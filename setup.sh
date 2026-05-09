#!/bin/bash
# AURORA-NAV Platform Setup Script
# Automated setup for local development environment

set -e  # Exit on error

echo "=================================="
echo "AURORA-NAV Platform Setup"
echo "=================================="
echo ""

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Function to print colored output
print_success() {
    echo -e "${GREEN}✓ $1${NC}"
}

print_error() {
    echo -e "${RED}✗ $1${NC}"
}

print_info() {
    echo -e "${YELLOW}ℹ $1${NC}"
}

# Check prerequisites
echo "Checking prerequisites..."

command -v python3 >/dev/null 2>&1 || { print_error "Python 3 is required but not installed. Aborting."; exit 1; }
command -v node >/dev/null 2>&1 || { print_error "Node.js is required but not installed. Aborting."; exit 1; }
command -v docker >/dev/null 2>&1 || { print_error "Docker is required but not installed. Aborting."; exit 1; }
command -v docker-compose >/dev/null 2>&1 || { print_error "Docker Compose is required but not installed. Aborting."; exit 1; }

print_success "All prerequisites found"
echo ""

# Display Python and Node versions
PYTHON_VERSION=$(python3 --version)
NODE_VERSION=$(node --version)
print_info "Python: $PYTHON_VERSION"
print_info "Node: $NODE_VERSION"
echo ""

# Setup Backend
echo "=================================="
echo "Setting up Backend"
echo "=================================="

cd backend

# Create virtual environment if it doesn't exist
if [ ! -d "venv" ]; then
    print_info "Creating Python virtual environment..."
    python3 -m venv venv
    print_success "Virtual environment created"
else
    print_info "Virtual environment already exists"
fi

# Activate virtual environment
print_info "Activating virtual environment..."
source venv/bin/activate

# Install dependencies
print_info "Installing Python dependencies..."
pip install --upgrade pip
pip install -e .
pip install -e ".[dev]"
print_success "Python dependencies installed"

# Check .env file
if [ ! -f ".env" ]; then
    print_error "Backend .env file not found!"
    print_info "Please create backend/.env with database credentials"
    exit 1
else
    print_success "Backend .env file found"
fi

cd ..

# Setup Frontend
echo ""
echo "=================================="
echo "Setting up Frontend"
echo "=================================="

cd frontend

# Install dependencies
print_info "Installing Node.js dependencies..."
npm install
print_success "Node.js dependencies installed"

# Check .env.local file
if [ ! -f ".env.local" ]; then
    print_error "Frontend .env.local file not found!"
    print_info "Please create frontend/.env.local with API URL"
    exit 1
else
    print_success "Frontend .env.local file found"
fi

cd ..

# Setup Docker services
echo ""
echo "=================================="
echo "Starting Docker Services"
echo "=================================="

print_info "Starting PostgreSQL and Redis containers..."
docker-compose up -d postgres redis

# Wait for PostgreSQL to be ready
print_info "Waiting for PostgreSQL to be ready..."
sleep 5

# Run database migrations
echo ""
echo "=================================="
echo "Running Database Migrations"
echo "=================================="

cd backend
source venv/bin/activate

print_info "Running Alembic migrations..."
alembic upgrade head
print_success "Database migrations completed"

cd ..

# Final status
echo ""
echo "=================================="
echo "Setup Complete!"
echo "=================================="
echo ""
print_success "Backend setup complete"
print_success "Frontend setup complete"
print_success "Docker services running"
print_success "Database migrations applied"
echo ""
echo "Next steps:"
echo "1. Start the backend:  cd backend && source venv/bin/activate && uvicorn app.main:app --reload"
echo "2. Start the frontend: cd frontend && npm run dev"
echo "3. Access the application:"
echo "   - Frontend: http://localhost:3000"
echo "   - Backend API: http://localhost:8000"
echo "   - API Docs: http://localhost:8000/api/v1/docs"
echo ""
print_info "For production deployment, use: docker-compose up -d"
echo ""
