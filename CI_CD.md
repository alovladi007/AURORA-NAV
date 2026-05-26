# 🔄 CI/CD Pipeline Documentation

Complete CI/CD pipeline for AURORA-NAV with GitHub Actions and ArgoCD GitOps.

## 📋 Table of Contents

- [Overview](#overview)
- [Workflows](#workflows)
- [ArgoCD GitOps](#argocd-gitops)
- [Semantic Versioning](#semantic-versioning)
- [Deployment Environments](#deployment-environments)
- [Security](#security)
- [Troubleshooting](#troubleshooting)

---

## 🎯 Overview

The AURORA-NAV CI/CD pipeline provides:

- **Continuous Integration**: Automated testing, linting, security scanning
- **Continuous Deployment**: Automated Docker image builds and Kubernetes deployments
- **GitOps**: ArgoCD for declarative infrastructure and application management
- **Semantic Versioning**: Automated version management and changelog generation
- **Multi-Environment**: Development, Staging, Production environments

### Pipeline Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                     Developer Workflow                       │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ▼
    ┌──────────────────────────────────────────────┐
    │  1. Push to Branch / Create Pull Request     │
    └──────────────────┬───────────────────────────┘
                       │
                       ▼
    ┌─────────────────────────────────────────────────┐
    │  2. CI Workflow (ci.yml)                        │
    │     ├── Backend Tests (pytest + coverage)       │
    │     ├── Frontend Tests (Jest + coverage)        │
    │     ├── Microservices Tests                     │
    │     ├── Security Scan (Trivy)                   │
    │     └── Docker Build Test                       │
    └──────────────────┬──────────────────────────────┘
                       │
                       ▼
    ┌─────────────────────────────────────────────────┐
    │  3. Merge to Main/Develop                       │
    └──────────────────┬──────────────────────────────┘
                       │
                       ▼
    ┌─────────────────────────────────────────────────┐
    │  4. Semantic Release (release.yml)              │
    │     ├── Analyze commits (conventional format)   │
    │     ├── Generate CHANGELOG.md                   │
    │     ├── Bump version                            │
    │     ├── Package Helm chart                      │
    │     ├── Create GitHub Release                   │
    │     └── Tag repository                          │
    └──────────────────┬──────────────────────────────┘
                       │
                       ▼
    ┌─────────────────────────────────────────────────┐
    │  5. CD Workflow (cd-microservices.yml)          │
    │     ├── Build Docker images                     │
    │     ├── Push to GitHub Container Registry       │
    │     ├── Tag with semantic version               │
    │     └── Update Helm values                      │
    └──────────────────┬──────────────────────────────┘
                       │
                       ▼
    ┌─────────────────────────────────────────────────┐
    │  6. ArgoCD Sync                                 │
    │     ├── Detect manifest changes                 │
    │     ├── Deploy to Kubernetes                    │
    │     ├── Health check                            │
    │     └── Self-heal on drift                      │
    └─────────────────────────────────────────────────┘
```

---

## 🔧 Workflows

### 1. CI Workflow (`ci.yml`)

**Triggers:**
- Push to `main`, `develop`, `feature/**` branches
- Pull requests to `main`, `develop`
- Manual dispatch

**Jobs:**

#### Backend Tests
- Python 3.11 with PostgreSQL 15 and Redis 7
- Run `ruff` for linting
- Run `mypy` for type checking
- Run `pytest` with coverage
- Upload coverage to Codecov

#### Frontend Tests
- Node.js 20
- Run ESLint for linting
- Run TypeScript type checking
- Build production bundle
- Run Jest tests (when configured)

#### Microservices Tests
- Matrix build for all 4 services
- Pytest for each service
- Integration tests

#### Security Scan
- Trivy vulnerability scanner
- Python safety check
- NPM audit
- Upload results to GitHub Security

#### Docker Build Test
- Build all images without pushing
- Verify Dockerfile syntax
- Cache layers for faster builds

### 2. CD Workflow (`cd-microservices.yml`)

**Triggers:**
- Push to `main` branch
- Version tags (`v*.*.*`)
- Manual dispatch (with environment selection)

**Jobs:**

#### Determine Version
- Extract version from git tags
- Generate short commit SHA
- Output version for other jobs

#### Build Backend/Frontend/Microservices
- Build Docker images in parallel
- Push to GitHub Container Registry (`ghcr.io`)
- Tag with multiple versions:
  - Semantic version (e.g., `1.2.3`)
  - Branch name (e.g., `main`)
  - Commit SHA (e.g., `main-abc1234`)
  - `latest` (for main branch)

#### Update Manifests
- Update Helm `values.yaml` with new image tags
- Commit and push changes
- Triggers ArgoCD sync

#### Create Release
- Generate changelog from commits
- Create GitHub Release
- List all Docker images
- Include deployment instructions

### 3. Release Workflow (`release.yml`)

**Triggers:**
- Push to `main`, `develop`, `release/**` branches

**Semantic Release Process:**

1. **Analyze Commits**
   - Parse conventional commit messages
   - Determine version bump (major, minor, patch)

2. **Generate Release Notes**
   - Group commits by type (feat, fix, etc.)
   - Create CHANGELOG.md
   - Format with emojis

3. **Bump Version**
   - Update version in files
   - Package Helm chart
   - Create git tag

4. **Publish**
   - Create GitHub Release
   - Upload Helm chart artifact
   - Comment on issues/PRs

**Commit Message Format:**

```
<type>(<scope>): <subject>

<body>

<footer>
```

**Types:**
- `feat`: New feature → minor version bump
- `fix`: Bug fix → patch version bump
- `perf`: Performance improvement → patch version bump
- `docs`: Documentation → patch version bump (if README)
- `BREAKING CHANGE`: in footer → major version bump

**Examples:**

```bash
# Minor version bump (1.2.0 → 1.3.0)
git commit -m "feat(navigation): add USBL positioning algorithm"

# Patch version bump (1.2.0 → 1.2.1)
git commit -m "fix(backend): resolve DVL data parsing error"

# Major version bump (1.2.0 → 2.0.0)
git commit -m "feat(api): redesign REST API structure

BREAKING CHANGE: API endpoints have been restructured"

# Multiple changes
git commit -m "feat(simulation): add ocean current simulation

- Implement 3D current field
- Add current visualization
- Update mission configuration schema

Closes #123"
```

---

## 🚀 ArgoCD GitOps

### Setup ArgoCD

**1. Install ArgoCD in Kubernetes:**

```bash
kubectl create namespace argocd
kubectl apply -n argocd -f https://raw.githubusercontent.com/argoproj/argo-cd/stable/manifests/install.yaml
```

**2. Access ArgoCD UI:**

```bash
kubectl port-forward svc/argocd-server -n argocd 8080:443

# Get admin password
kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath="{.data.password}" | base64 -d
```

**3. Deploy AURORA-NAV Applications:**

```bash
# Create project
kubectl apply -f argocd/project.yaml

# Deploy applications
kubectl apply -f argocd/application.yaml
```

### ArgoCD Application Structure

**Three applications (one per environment):**

1. **aurora-nav-development**
   - Namespace: `aurora-nav-dev`
   - Branch: `develop`
   - Values: `values-dev.yaml`
   - Auto-sync: Enabled

2. **aurora-nav-staging**
   - Namespace: `aurora-nav-staging`
   - Branch: `develop`
   - Values: `values-staging.yaml`
   - Auto-sync: Enabled

3. **aurora-nav-production**
   - Namespace: `aurora-nav-prod`
   - Branch: `main`
   - Values: `values-production.yaml`
   - Auto-sync: Enabled with sync window
   - Sync Window: Sundays at 2 AM (4-hour window)

### GitOps Workflow

**How it works:**

1. **Developer pushes code** → GitHub
2. **CI/CD builds images** → Container Registry
3. **CD updates manifests** → Commits new image tags
4. **ArgoCD detects change** → Polls Git every 3 minutes
5. **ArgoCD syncs** → Applies to Kubernetes
6. **ArgoCD monitors** → Self-heals on drift

**Manual Sync:**

```bash
# Sync specific application
argocd app sync aurora-nav-production

# Sync with force
argocd app sync aurora-nav-production --force

# Sync specific resource
argocd app sync aurora-nav-production --resource apps:Deployment:backend-integrated
```

**View Status:**

```bash
# Application status
argocd app get aurora-nav-production

# List applications
argocd app list

# View sync history
argocd app history aurora-nav-production
```

---

## 📦 Semantic Versioning

AURORA-NAV follows [Semantic Versioning 2.0.0](https://semver.org/):

**Version Format:** `MAJOR.MINOR.PATCH`

- **MAJOR**: Breaking changes (API incompatibility)
- **MINOR**: New features (backward compatible)
- **PATCH**: Bug fixes (backward compatible)

**Pre-release Versions:**

- `1.0.0-beta.1`: Beta release from `develop` branch
- `1.0.0-rc.1`: Release candidate from `release/*` branch

**Version Management:**

Versioning is **fully automated** via semantic-release:

1. Write conventional commit messages
2. Push to `main` or `develop`
3. Release workflow determines version bump
4. Automatically creates tag and release

**No manual version bumping needed!**

---

## 🌍 Deployment Environments

### Development

**Purpose:** Local testing, rapid iteration

**Configuration:**
- File: `values-dev.yaml`
- Namespace: `aurora-nav-dev`
- Replicas: 1 per service
- Resources: Minimal
- Istio: Disabled
- MLOps: Disabled
- Auto-deploy: Yes (from `develop`)

**Access:**
```bash
kubectl port-forward -n aurora-nav-dev svc/frontend 3000:3000
kubectl port-forward -n aurora-nav-dev svc/backend-integrated 8000:8000
```

### Staging

**Purpose:** Pre-production testing, QA

**Configuration:**
- File: `values-staging.yaml`
- Namespace: `aurora-nav-staging`
- Replicas: 2-5 per service (with HPA)
- Resources: Medium
- Istio: Enabled (PERMISSIVE mTLS)
- MLOps: Feast only
- Auto-deploy: Yes (from `develop`)
- Monitoring: Enabled

**Access:**
```bash
# Via ingress
https://staging.aurora-nav.company.com
```

### Production

**Purpose:** Live production environment

**Configuration:**
- File: `values-production.yaml`
- Namespace: `aurora-nav-prod`
- Replicas: 5-20 per service (with HPA)
- Resources: High
- Istio: Enabled (STRICT mTLS)
- MLOps: Full stack (Triton, Feast, Kubeflow)
- Auto-deploy: Yes (with sync window)
- Monitoring: Full observability stack
- Backup: Enabled

**Sync Window:**
- Schedule: Sundays at 2 AM
- Duration: 4 hours
- Manual sync: Allowed outside window

**Access:**
```bash
# Via ingress
https://aurora-nav.company.com
```

---

## 🔒 Security

### Secrets Management

**GitHub Secrets Required:**

```bash
GITHUB_TOKEN          # Automatically provided
DOCKER_USERNAME       # Docker Hub username
DOCKER_PASSWORD       # Docker Hub token
ARGOCD_TOKEN          # ArgoCD API token (optional)
```

**Kubernetes Secrets:**

Use **External Secrets Operator** in production:

```yaml
apiVersion: external-secrets.io/v1beta1
kind: ExternalSecret
metadata:
  name: aurora-db-credentials
spec:
  secretStoreRef:
    name: aws-secrets-manager
  target:
    name: aurora-db-credentials
  data:
    - secretKey: password
      remoteRef:
        key: aurora-nav/db-password
```

### Container Registry Access

**GitHub Container Registry (ghcr.io):**

```bash
# Login
echo $GITHUB_TOKEN | docker login ghcr.io -u USERNAME --password-stdin

# Pull image
docker pull ghcr.io/alovladi007/aurora-nav/backend:latest

# Make repository public
# Settings → Packages → Change visibility
```

### Security Scanning

**Automated Scans:**
- **Trivy**: Vulnerabilities in Docker images and file system
- **Safety**: Python dependencies
- **NPM Audit**: Node.js dependencies
- **CodeQL**: Code analysis (enable in GitHub settings)

**Results:**
- Uploaded to GitHub Security tab
- Annotated in pull requests
- Fail builds on critical vulnerabilities (optional)

---

## 🔍 Troubleshooting

### CI Failures

#### Tests Failing

```bash
# Run locally
cd backend
pytest tests/ -v

cd frontend
npm run test
```

#### Docker Build Failing

```bash
# Build locally
docker build -t test ./backend

# Check Dockerfile syntax
docker run --rm -i hadolint/hadolint < backend/Dockerfile
```

### CD Failures

#### Image Push Failing

```bash
# Check registry access
docker login ghcr.io

# Verify image was built
docker images | grep aurora-nav
```

#### Manifest Update Failing

```bash
# Check git permissions
git remote -v

# Manually update
git pull
sed -i 's/tag: ".*"/tag: "1.2.3"/g' helm/aurora-nav/values.yaml
git commit -m "chore: update image tags [skip ci]"
git push
```

### ArgoCD Issues

#### Application Out of Sync

```bash
# View differences
argocd app diff aurora-nav-production

# Force sync
argocd app sync aurora-nav-production --force

# Refresh (re-fetch from git)
argocd app refresh aurora-nav-production
```

#### Application Unhealthy

```bash
# View details
argocd app get aurora-nav-production --show-operation

# Check events
kubectl get events -n aurora-nav-prod --sort-by='.lastTimestamp'

# View pod logs
kubectl logs -n aurora-nav-prod -l app=backend-integrated --tail=100
```

#### Sync Loop

```bash
# Check ignored differences
argocd app get aurora-nav-production -o yaml | grep -A 10 ignoreDifferences

# Add ignore rule
kubectl edit application aurora-nav-production -n argocd
```

### Semantic Release Issues

#### No Release Created

**Common causes:**
- No conventional commits since last release
- Commits don't match release rules
- Already released

**Check:**
```bash
# View commit history
git log --oneline

# Dry-run semantic-release
npx semantic-release --dry-run
```

#### Wrong Version Bumped

**Fix commit message:**
```bash
# If not pushed yet
git commit --amend

# If already pushed, add fixup commit
git commit -m "fix: correct version bump"
```

---

## 📚 Best Practices

### Commit Messages

✅ **Good:**
```bash
feat(navigation): add Kalman filter for INS drift correction

Implements extended Kalman filter to reduce INS drift by 40%.
Uses DVL velocity updates when available.

Closes #456
```

❌ **Bad:**
```bash
update code
```

### Branch Strategy

```
main (production)
  ↑
  └─ release/1.x (release candidates)
       ↑
       └─ develop (integration)
            ↑
            └─ feature/new-algorithm (development)
```

### Testing

- Write tests before merging to `develop`
- CI must pass before merging
- Staging deployment before production
- Monitor after production deployment

### Rollback

**Quick rollback with ArgoCD:**

```bash
# Sync to previous version
argocd app sync aurora-nav-production --revision v1.2.3

# Or rollback
argocd app rollback aurora-nav-production
```

---

## 🎓 Getting Started

**For Developers:**

1. **Clone repository**
   ```bash
   git clone https://github.com/alovladi007/AURORA-NAV.git
   cd AURORA-NAV
   ```

2. **Create feature branch**
   ```bash
   git checkout -b feature/my-new-feature
   ```

3. **Make changes and commit**
   ```bash
   git add .
   git commit -m "feat(component): add new feature"
   ```

4. **Push and create PR**
   ```bash
   git push origin feature/my-new-feature
   # Create pull request on GitHub
   ```

5. **CI runs automatically**
   - Tests execute
   - Security scan runs
   - Docker build verifies

6. **Merge to develop**
   - Automatic deployment to dev/staging

7. **Merge develop to main**
   - Semantic release creates version
   - CD builds and pushes images
   - ArgoCD deploys to production

**For DevOps:**

1. **Set up secrets in GitHub**
   - Settings → Secrets and variables → Actions
   - Add required secrets

2. **Configure ArgoCD**
   ```bash
   kubectl apply -f argocd/project.yaml
   kubectl apply -f argocd/application.yaml
   ```

3. **Monitor deployments**
   - GitHub Actions tab
   - ArgoCD UI
   - Prometheus/Grafana

---

**CI/CD is fully automated! Just write good code and commit messages. 🚀**
