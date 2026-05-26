# ☁️ Cloud Deployment Guide

Deploy AURORA-NAV to AWS, GCP, or Azure with Terraform infrastructure as code.

## 📋 Table of Contents

- [Overview](#overview)
- [AWS Deployment (EKS)](#aws-deployment-eks)
- [GCP Deployment (GKE)](#gcp-deployment-gke)
- [Azure Deployment (AKS)](#azure-deployment-aks)
- [Cost Comparison](#cost-comparison)
- [Multi-Cloud Strategy](#multi-cloud-strategy)
- [Troubleshooting](#troubleshooting)

---

## 🎯 Overview

### What Gets Deployed

All cloud deployments include:

- **Kubernetes Cluster** (EKS/GKE/AKS)
  - 3+ node cluster with auto-scaling
  - GPU nodes for ML inference
  - High availability across zones

- **Managed Databases**
  - PostgreSQL (RDS/Cloud SQL/Azure Database)
  - Redis (ElastiCache/Memorystore/Azure Cache)
  - TimescaleDB on Kubernetes

- **Object Storage**
  - S3/GCS/Azure Blob for data lake
  - Backup storage

- **Networking**
  - Load balancer
  - CDN (CloudFront/Cloud CDN/Azure CDN)
  - DNS (Route53/Cloud DNS/Azure DNS)

- **Security**
  - IAM roles and policies
  - Network policies
  - Secrets management

- **Monitoring**
  - Cloud-native monitoring
  - Log aggregation
  - Alerting

### Prerequisites

**Tools Required:**

```bash
# Terraform
terraform --version  # >= 1.6

# Cloud CLI
aws --version        # AWS CLI >= 2.0
gcloud version       # gcloud CLI
az --version         # Azure CLI

# Kubernetes tools
kubectl version      # >= 1.28
helm version         # >= 3.13
```

**Cloud Accounts:**
- AWS, GCP, or Azure account with billing enabled
- Sufficient IAM permissions to create resources
- Credit card on file

---

## 🚀 AWS Deployment (EKS)

### Architecture

```
┌──────────────────────────────────────────────┐
│           Route 53 DNS                        │
│     (aurora-nav.company.com)                  │
└──────────────┬───────────────────────────────┘
               │
               ▼
┌──────────────────────────────────────────────┐
│     Application Load Balancer (ALB)          │
│    (SSL Termination + WAF)                   │
└──────────────┬───────────────────────────────┘
               │
     ┌─────────┴─────────┐
     │                   │
┌────▼─────────────────────────────────────────┐
│         Amazon EKS Cluster                    │
│  ┌──────────────────────────────────────┐   │
│  │   Worker Node Group (t3.xlarge)      │   │
│  │   - Backend Pods                      │   │
│  │   - Frontend Pods                     │   │
│  │   - Microservices                     │   │
│  └──────────────────────────────────────┘   │
│  ┌──────────────────────────────────────┐   │
│  │   Compute Node Group (c5.4xlarge)    │   │
│  │   - Simulation workloads              │   │
│  │   - Heavy computations                │   │
│  └──────────────────────────────────────┘   │
│  ┌──────────────────────────────────────┐   │
│  │   GPU Node Group (g4dn.2xlarge)      │   │
│  │   - ML inference (Triton)             │   │
│  │   - Model training                    │   │
│  └──────────────────────────────────────┘   │
└───────────────┬────────────┬─────────────────┘
                │            │
      ┌─────────┴────┐  ┌────▼────────────┐
      │   RDS        │  │  ElastiCache    │
      │  PostgreSQL  │  │     Redis       │
      │  Multi-AZ    │  │   Cluster       │
      └──────────────┘  └─────────────────┘
                │
      ┌─────────▼────────────────┐
      │   S3 Data Lake           │
      │ (Sensor data, backups)   │
      └──────────────────────────┘
```

### Cost Estimate

**Production (Monthly):**
- EKS Cluster: $75
- EC2 Instances (5x t3.xlarge): ~$750
- GPU Instances (2x g4dn.2xlarge): ~$1,200
- RDS PostgreSQL (db.r6g.2xlarge): ~$600
- ElastiCache Redis: ~$150
- ALB: ~$25
- Data Transfer: ~$100
- S3 Storage (1TB): ~$23
- **Total: ~$2,923/month**

**Development (Monthly):**
- EKS Cluster: $75
- EC2 Instances (2x t3.large): ~$150
- RDS PostgreSQL (db.t3.large): ~$150
- ElastiCache Redis: ~$50
- **Total: ~$425/month**

### Step-by-Step Deployment

#### 1. Configure AWS Credentials

```bash
# Configure AWS CLI
aws configure
# Enter: Access Key ID, Secret Access Key, Region (us-east-1), Format (json)

# Verify
aws sts get-caller-identity
```

#### 2. Initialize Terraform

```bash
cd terraform/aws

# Copy and customize variables
cp terraform.tfvars.example terraform.tfvars
nano terraform.tfvars

# Initialize Terraform
terraform init
```

#### 3. Review Infrastructure Plan

```bash
terraform plan -out=plan.tfplan

# Review the resources that will be created
# Expected: ~50-70 resources
```

#### 4. Apply Infrastructure

```bash
terraform apply plan.tfplan

# This takes ~15-20 minutes
# Watch for errors
```

#### 5. Configure kubectl

```bash
# Get the command from Terraform output
terraform output configure_kubectl

# Or manually
aws eks update-kubeconfig --region us-east-1 --name aurora-nav-production

# Verify
kubectl get nodes
```

#### 6. Deploy AURORA-NAV

```bash
# Install ArgoCD (or use Helm directly)
kubectl create namespace argocd
kubectl apply -n argocd -f https://raw.githubusercontent.com/argoproj/argo-cd/stable/manifests/install.yaml

# Deploy AURORA-NAV
kubectl apply -f ../../argocd/application.yaml

# Or with Helm
cd ../../helm/aurora-nav
helm install aurora-nav . -n aurora-nav-prod --create-namespace -f values-production.yaml \
  --set global.domain=aurora-nav.company.com \
  --set backend.env.DATABASE_URL="$(terraform -chdir=../../terraform/aws output -raw rds_endpoint)"
```

#### 7. Configure DNS

```bash
# Get ALB DNS name
kubectl get ingress -n aurora-nav-prod

# Create Route53 CNAME record
aws route53 change-resource-record-sets --hosted-zone-id YOUR_ZONE_ID --change-batch '{
  "Changes": [{
    "Action": "CREATE",
    "ResourceRecordSet": {
      "Name": "aurora-nav.company.com",
      "Type": "CNAME",
      "TTL": 300,
      "ResourceRecords": [{"Value": "your-alb-dns-name.elb.amazonaws.com"}]
    }
  }]
}'
```

#### 8. Enable SSL/TLS

```bash
# Install cert-manager
kubectl apply -f https://github.com/cert-manager/cert-manager/releases/download/v1.13.0/cert-manager.yaml

# Create Let's Encrypt issuer
kubectl apply -f - <<EOF
apiVersion: cert-manager.io/v1
kind: ClusterIssuer
metadata:
  name: letsencrypt-prod
spec:
  acme:
    server: https://acme-v02.api.letsencrypt.org/directory
    email: admin@company.com
    privateKeySecretRef:
      name: letsencrypt-prod
    solvers:
    - http01:
        ingress:
          class: alb
EOF

# Certificate will be auto-provisioned by Ingress
```

#### 9. Verify Deployment

```bash
# Check all pods
kubectl get pods -n aurora-nav-prod

# Check services
kubectl get svc -n aurora-nav-prod

# Access application
open https://aurora-nav.company.com
```

### AWS-Specific Features

#### Auto Scaling

```bash
# EKS auto-scales node groups based on demand
# Configure Cluster Autoscaler
kubectl apply -f https://raw.githubusercontent.com/kubernetes/autoscaler/master/cluster-autoscaler/cloudprovider/aws/examples/cluster-autoscaler-autodiscover.yaml

# Edit deployment to add cluster name
kubectl -n kube-system edit deployment cluster-autoscaler
# Add: --node-group-auto-discovery=asg:tag=k8s.io/cluster-autoscaler/enabled,k8s.io/cluster-autoscaler/aurora-nav-production
```

#### Cost Optimization

**Use Spot Instances for compute workloads:**

```hcl
# In terraform.tfvars
node_groups = {
  compute = {
    desired_size   = 3
    min_size       = 2
    max_size       = 10
    instance_types = ["c5.4xlarge", "c5a.4xlarge"]
    capacity_type  = "SPOT"  # Up to 90% cost savings
  }
}
```

**Enable S3 Intelligent-Tiering:**

```bash
aws s3api put-bucket-intelligent-tiering-configuration \
  --bucket aurora-nav-datalake-production \
  --id EntireDataLake \
  --intelligent-tiering-configuration file://s3-tiering.json
```

#### Monitoring

```bash
# Enable Container Insights
aws eks update-cluster-config \
  --name aurora-nav-production \
  --logging '{"clusterLogging":[{"types":["api","audit","authenticator","controllerManager","scheduler"],"enabled":true}]}'

# View logs in CloudWatch
aws logs tail /aws/eks/aurora-nav-production/cluster --follow
```

---

## 🌐 GCP Deployment (GKE)

### Architecture

Similar to AWS but uses:
- **GKE** instead of EKS
- **Cloud SQL** instead of RDS
- **Memorystore** instead of ElastiCache
- **Cloud Storage** instead of S3
- **Cloud Load Balancing** instead of ALB

### Cost Estimate

**Production (Monthly):**
- GKE Cluster: Free (pay for nodes only)
- Compute Nodes (5x n2-standard-8): ~$1,000
- GPU Nodes (2x n1-standard-4 + T4): ~$800
- Cloud SQL PostgreSQL: ~$400
- Memorystore Redis: ~$120
- Load Balancer: ~$20
- Cloud Storage (1TB): ~$20
- **Total: ~$2,360/month** (Cheaper than AWS!)

### Quick Start

```bash
# 1. Setup GCP CLI
gcloud init
gcloud config set project aurora-nav-prod

# 2. Deploy with Terraform
cd terraform/gcp
terraform init
terraform apply

# 3. Configure kubectl
gcloud container clusters get-credentials aurora-nav-production --region us-central1

# 4. Deploy application
helm install aurora-nav ../../helm/aurora-nav -n aurora-nav-prod --create-namespace

# Done!
```

### GCP-Specific Features

**Autopilot Mode** (Fully managed):
```bash
gcloud container clusters create-auto aurora-nav-production \
  --region=us-central1 \
  --release-channel=regular
```

**Cloud Armor** (DDoS protection):
```bash
gcloud compute security-policies create aurora-nav-policy \
  --description "AURORA-NAV DDoS protection"

gcloud compute security-policies rules create 1000 \
  --security-policy aurora-nav-policy \
  --expression "origin.region_code == 'CN'" \
  --action "deny-403"
```

---

## ⚡ Azure Deployment (AKS)

### Architecture

Uses:
- **AKS** (Azure Kubernetes Service)
- **Azure Database for PostgreSQL**
- **Azure Cache for Redis**
- **Azure Blob Storage**
- **Azure Load Balancer**

### Cost Estimate

**Production (Monthly):**
- AKS Cluster: Free
- VMs (5x Standard_D8s_v3): ~$1,200
- GPU VMs (2x NC6s_v3): ~$1,800
- Azure Database PostgreSQL: ~$500
- Azure Cache Redis: ~$150
- Load Balancer: ~$20
- Blob Storage (1TB): ~$18
- **Total: ~$3,688/month** (Most expensive)

### Quick Start

```bash
# 1. Login to Azure
az login
az account set --subscription "Your Subscription"

# 2. Deploy with Terraform
cd terraform/azure
terraform init
terraform apply

# 3. Configure kubectl
az aks get-credentials --resource-group aurora-nav-rg --name aurora-nav-production

# 4. Deploy application
helm install aurora-nav ../../helm/aurora-nav -n aurora-nav-prod --create-namespace
```

### Azure-Specific Features

**Azure Monitor Integration:**
```bash
az aks enable-addons --resource-group aurora-nav-rg \
  --name aurora-nav-production \
  --addons monitoring
```

**Azure AD Integration:**
```bash
az aks update --resource-group aurora-nav-rg \
  --name aurora-nav-production \
  --enable-aad \
  --aad-admin-group-object-ids YOUR_AD_GROUP_ID
```

---

## 💰 Cost Comparison

| Service | AWS | GCP | Azure |
|---------|-----|-----|-------|
| **Monthly (Prod)** | $2,923 | $2,360 | $3,688 |
| **Monthly (Dev)** | $425 | $320 | $480 |
| **Free Tier** | 12 months | Always | 12 months |
| **Best For** | Enterprise, compliance | Cost-effective, ML/AI | Microsoft ecosystem |

**Winner:** GCP (20% cheaper than AWS, 36% cheaper than Azure)

### Cost Optimization Tips

1. **Use Reserved Instances/Committed Use Discounts**
   - AWS: Save up to 72%
   - GCP: Save up to 57%
   - Azure: Save up to 72%

2. **Right-size Resources**
   - Start small, scale up
   - Use auto-scaling
   - Monitor utilization

3. **Use Spot/Preemptible Instances**
   - For non-critical workloads
   - Up to 90% savings
   - Handle interruptions gracefully

4. **Optimize Storage**
   - Use lifecycle policies
   - Archive old data
   - Enable compression

5. **Choose Region Wisely**
   - Oregon (us-west-2) often cheapest
   - Avoid expensive regions (Tokyo, São Paulo)

---

## 🌍 Multi-Cloud Strategy

### Why Multi-Cloud?

- **Avoid vendor lock-in**
- **Geographic redundancy**
- **Cost optimization** (use cheapest cloud per workload)
- **Disaster recovery**

### Recommended Approach

**Primary:** GCP (cost-effective)
**Secondary:** AWS (backup/DR)
**Avoid:** Spreading too thin

### Multi-Cloud Setup

```bash
# Deploy to GCP (primary)
cd terraform/gcp
terraform apply

# Deploy to AWS (DR)
cd terraform/aws
terraform apply -var="environment=disaster-recovery"

# Configure failover DNS
# Use Cloudflare or AWS Route53 with health checks
```

---

## 🔍 Troubleshooting

### Common Issues

#### Terraform Apply Fails

```bash
# Resource quota exceeded
# Solution: Request quota increase
aws service-quotas request-service-quota-increase \
  --service-code eks \
  --quota-code L-1194D53C \
  --desired-value 10

# Invalid credentials
# Solution: Re-run aws configure
aws configure list
```

#### Cluster Not Accessible

```bash
# Update kubeconfig
aws eks update-kubeconfig --name aurora-nav-production --region us-east-1

# Check IAM permissions
aws eks describe-cluster --name aurora-nav-production

# Verify security groups
aws eks describe-cluster --name aurora-nav-production --query 'cluster.resourcesVpcConfig'
```

#### High Costs

```bash
# Check cost breakdown
aws ce get-cost-and-usage \
  --time-period Start=2024-01-01,End=2024-01-31 \
  --granularity MONTHLY \
  --metrics BlendedCost \
  --group-by Type=SERVICE

# Set billing alerts
aws budgets create-budget --account-id YOUR_ACCOUNT_ID --budget file://budget.json
```

---

## 📚 Additional Resources

### AWS
- [EKS Best Practices](https://aws.github.io/aws-eks-best-practices/)
- [EKS Workshop](https://www.eksworkshop.com/)
- [AWS Well-Architected Framework](https://aws.amazon.com/architecture/well-architected/)

### GCP
- [GKE Documentation](https://cloud.google.com/kubernetes-engine/docs)
- [GCP Best Practices](https://cloud.google.com/architecture/best-practices-for-running-cost-effective-kubernetes-applications-on-gke)

### Azure
- [AKS Documentation](https://docs.microsoft.com/en-us/azure/aks/)
- [Azure Architecture Center](https://docs.microsoft.com/en-us/azure/architecture/)

---

**Deploy to any cloud in <30 minutes with Terraform! ☁️**
