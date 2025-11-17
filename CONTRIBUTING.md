# Contributing to AURORA-NAV Enterprise

Thank you for your interest in contributing to AURORA-NAV Enterprise!

## Development Setup

### Prerequisites

- Docker and Docker Compose
- Git
- (Optional) Python 3.11+ for local backend development
- (Optional) Node.js 18+ for local frontend development

### Getting Started

1. Clone the repository:
```bash
git clone <repository-url>
cd AURORA-NAV
```

2. Copy environment files:
```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env
```

3. Start all services with Docker Compose:
```bash
make up
# or
docker-compose up -d
```

4. Run database migrations:
```bash
make migrate
# or
docker-compose exec backend alembic upgrade head
```

5. Access the application:
- Frontend: http://localhost:3000
- Backend API: http://localhost:8000
- API Documentation: http://localhost:8000/api/v1/docs

## Development Workflow

### Backend Development

The backend is a FastAPI application with SQLAlchemy ORM and PostgreSQL database.

**Directory Structure:**
- `backend/app/api/` - API endpoints
- `backend/app/models/` - Database models
- `backend/app/schemas/` - Pydantic schemas
- `backend/app/core/` - Core utilities (config, security, etc.)
- `backend/app/sim/` - Simulation engine modules

**Running tests:**
```bash
make test
# or
docker-compose exec backend pytest
```

**Creating a new migration:**
```bash
make makemigrations m="description of changes"
# or
docker-compose exec backend alembic revision --autogenerate -m "description"
```

**Code style:**
- Use Black for formatting: `black .`
- Use Ruff for linting: `ruff check .`
- Use mypy for type checking: `mypy .`

### Frontend Development

The frontend is a Next.js 14 application with TypeScript and TailwindCSS.

**Directory Structure:**
- `frontend/src/app/` - Next.js app routes (pages)
- `frontend/src/components/` - Reusable React components
- `frontend/src/lib/` - Utilities and API client
- `frontend/src/types/` - TypeScript type definitions

**Running locally (outside Docker):**
```bash
cd frontend
npm install
npm run dev
```

**Code style:**
- Use ESLint: `npm run lint`
- Use Prettier (if configured): `npm run format`

## Coding Standards

### Backend (Python)

- Follow PEP 8 style guide
- Use type hints for function parameters and return values
- Write docstrings for all public functions and classes
- Keep functions focused and under 50 lines when possible
- Use meaningful variable names

### Frontend (TypeScript)

- Use functional components with hooks
- Follow React best practices
- Use TypeScript strict mode
- Export types from a central location
- Use meaningful component and function names

## Commit Messages

Follow the conventional commits format:

```
<type>(<scope>): <subject>

<body>

<footer>
```

**Types:**
- `feat`: New feature
- `fix`: Bug fix
- `docs`: Documentation changes
- `style`: Code style changes (formatting, etc.)
- `refactor`: Code refactoring
- `test`: Adding or updating tests
- `chore`: Maintenance tasks

**Examples:**
```
feat(api): add mission planning endpoint
fix(frontend): resolve authentication redirect loop
docs(readme): update installation instructions
```

## Pull Request Process

1. Create a feature branch from `main`:
   ```bash
   git checkout -b feature/your-feature-name
   ```

2. Make your changes and commit them with clear messages

3. Push to your fork and create a pull request

4. Ensure all tests pass and the code builds successfully

5. Request review from maintainers

6. Address any feedback and make necessary changes

## Testing

### Backend Tests

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=app --cov-report=html

# Run specific test file
pytest tests/test_auth.py
```

### Frontend Tests

```bash
cd frontend

# Run tests
npm test

# Run tests in watch mode
npm test -- --watch
```

## Documentation

- Update README.md when adding new features
- Document API endpoints in code with docstrings
- Add JSDoc comments for complex TypeScript functions
- Update architecture.md for significant architectural changes

## Questions or Issues?

- Open an issue on GitHub
- Contact the maintainers
- Check existing documentation in the `docs/` directory

## License

By contributing, you agree that your contributions will be licensed under the same license as the project.
