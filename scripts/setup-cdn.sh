#!/bin/bash
# CDN Configuration Script for AURORA-NAV
# Configures CloudFlare or AWS CloudFront for static asset delivery

set -e

# Configuration
CDN_PROVIDER="${CDN_PROVIDER:-cloudflare}"  # cloudflare or cloudfront
DOMAIN="${DOMAIN:-aurora-nav.example.com}"
API_DOMAIN="${API_DOMAIN:-api.aurora-nav.example.com}"
CLOUDFLARE_API_KEY="${CLOUDFLARE_API_KEY:-}"
CLOUDFLARE_ZONE_ID="${CLOUDFLARE_ZONE_ID:-}"
AWS_DISTRIBUTION_ID="${AWS_DISTRIBUTION_ID:-}"

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

print_info() {
    echo -e "${BLUE}ℹ${NC} $1"
}

print_success() {
    echo -e "${GREEN}✓${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}⚠${NC} $1"
}

# Configure CloudFlare
configure_cloudflare() {
    print_info "Configuring CloudFlare CDN..."

    if [ -z "$CLOUDFLARE_API_KEY" ] || [ -z "$CLOUDFLARE_ZONE_ID" ]; then
        print_warning "CloudFlare credentials not provided"
        print_info "Set CLOUDFLARE_API_KEY and CLOUDFLARE_ZONE_ID environment variables"
        return
    fi

    # Create CloudFlare configuration
    cat > config/cloudflare-rules.json << 'EOF'
{
  "cache_rules": [
    {
      "description": "Cache static assets",
      "expression": "(http.request.uri.path matches \".*\\.(js|css|png|jpg|jpeg|gif|svg|woff|woff2|ttf|eot|ico)$\")",
      "action": "cache",
      "cache_ttl": 604800
    },
    {
      "description": "Cache API responses (1 minute)",
      "expression": "(http.request.uri.path matches \"/api/v1/simulations/.*\")",
      "action": "cache",
      "cache_ttl": 60
    }
  ],
  "page_rules": [
    {
      "url": "*._next/static/*",
      "cache_level": "cache_everything",
      "edge_cache_ttl": 31536000
    },
    {
      "url": "*.${DOMAIN}/public/*",
      "cache_level": "cache_everything",
      "edge_cache_ttl": 604800
    }
  ],
  "performance": {
    "minify": {
      "js": true,
      "css": true,
      "html": true
    },
    "brotli": true,
    "early_hints": true,
    "http2": true,
    "http3": true
  }
}
EOF

    print_success "CloudFlare configuration created"
    print_info "Apply configuration manually via CloudFlare dashboard or API"
}

# Configure AWS CloudFront
configure_cloudfront() {
    print_info "Configuring AWS CloudFront CDN..."

    # Create CloudFront configuration
    cat > config/cloudfront-config.json << EOF
{
  "CallerReference": "aurora-nav-$(date +%s)",
  "Comment": "AURORA-NAV CDN Distribution",
  "Enabled": true,
  "Origins": {
    "Quantity": 2,
    "Items": [
      {
        "Id": "aurora-frontend",
        "DomainName": "${DOMAIN}",
        "CustomOriginConfig": {
          "HTTPPort": 80,
          "HTTPSPort": 443,
          "OriginProtocolPolicy": "https-only",
          "OriginSSLProtocols": {
            "Quantity": 1,
            "Items": ["TLSv1.2"]
          }
        }
      },
      {
        "Id": "aurora-api",
        "DomainName": "${API_DOMAIN}",
        "CustomOriginConfig": {
          "HTTPPort": 80,
          "HTTPSPort": 443,
          "OriginProtocolPolicy": "https-only"
        }
      }
    ]
  },
  "DefaultCacheBehavior": {
    "TargetOriginId": "aurora-frontend",
    "ViewerProtocolPolicy": "redirect-to-https",
    "AllowedMethods": {
      "Quantity": 7,
      "Items": ["GET", "HEAD", "OPTIONS", "PUT", "POST", "PATCH", "DELETE"]
    },
    "CachedMethods": {
      "Quantity": 2,
      "Items": ["GET", "HEAD"]
    },
    "Compress": true,
    "MinTTL": 0,
    "DefaultTTL": 86400,
    "MaxTTL": 31536000
  },
  "CacheBehaviors": {
    "Quantity": 2,
    "Items": [
      {
        "PathPattern": "/_next/static/*",
        "TargetOriginId": "aurora-frontend",
        "ViewerProtocolPolicy": "https-only",
        "Compress": true,
        "MinTTL": 31536000,
        "DefaultTTL": 31536000,
        "MaxTTL": 31536000
      },
      {
        "PathPattern": "/api/*",
        "TargetOriginId": "aurora-api",
        "ViewerProtocolPolicy": "https-only",
        "AllowedMethods": {
          "Quantity": 7,
          "Items": ["GET", "HEAD", "OPTIONS", "PUT", "POST", "PATCH", "DELETE"]
        },
        "Compress": true,
        "MinTTL": 0,
        "DefaultTTL": 60,
        "MaxTTL": 3600
      }
    ]
  }
}
EOF

    print_success "CloudFront configuration created"

    if command -v aws &> /dev/null; then
        print_info "Creating CloudFront distribution..."
        aws cloudfront create-distribution \
            --distribution-config file://config/cloudfront-config.json \
            > config/cloudfront-distribution.json

        print_success "CloudFront distribution created"
    else
        print_warning "AWS CLI not found. Apply configuration manually."
    fi
}

# Create Next.js CDN configuration
configure_nextjs_cdn() {
    print_info "Configuring Next.js for CDN..."

    cat > frontend/next.config.cdn.js << 'EOF'
/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  swcMinify: true,
  output: 'standalone',

  // CDN Configuration
  assetPrefix: process.env.CDN_URL || '',

  images: {
    domains: ['cdn.aurora-nav.example.com'],
    loader: 'custom',
    loaderFile: './cdn-loader.js',
  },

  // Optimize for CDN
  compress: true,
  poweredByHeader: false,

  async headers() {
    return [
      {
        source: '/_next/static/:path*',
        headers: [
          {
            key: 'Cache-Control',
            value: 'public, max-age=31536000, immutable',
          },
        ],
      },
      {
        source: '/public/:path*',
        headers: [
          {
            key: 'Cache-Control',
            value: 'public, max-age=604800, must-revalidate',
          },
        ],
      },
    ];
  },
};

module.exports = nextConfig;
EOF

    print_success "Next.js CDN configuration created"
}

# Create cache purge script
create_cache_purge_script() {
    print_info "Creating cache purge script..."

    cat > scripts/purge-cdn-cache.sh << 'EOF'
#!/bin/bash
# Purge CDN cache after deployment

set -e

CDN_PROVIDER="${CDN_PROVIDER:-cloudflare}"

if [ "$CDN_PROVIDER" == "cloudflare" ]; then
    if [ -n "$CLOUDFLARE_API_KEY" ] && [ -n "$CLOUDFLARE_ZONE_ID" ]; then
        echo "Purging CloudFlare cache..."
        curl -X POST "https://api.cloudflare.com/client/v4/zones/${CLOUDFLARE_ZONE_ID}/purge_cache" \
            -H "Authorization: Bearer ${CLOUDFLARE_API_KEY}" \
            -H "Content-Type: application/json" \
            --data '{"purge_everything":true}'
        echo "✓ CloudFlare cache purged"
    fi
elif [ "$CDN_PROVIDER" == "cloudfront" ]; then
    if [ -n "$AWS_DISTRIBUTION_ID" ]; then
        echo "Purging CloudFront cache..."
        aws cloudfront create-invalidation \
            --distribution-id ${AWS_DISTRIBUTION_ID} \
            --paths "/*"
        echo "✓ CloudFront cache purged"
    fi
fi
EOF

    chmod +x scripts/purge-cdn-cache.sh

    print_success "Cache purge script created"
}

# Main execution
main() {
    echo "========================================="
    echo "AURORA-NAV CDN Configuration"
    echo "========================================="
    echo ""

    mkdir -p config

    case $CDN_PROVIDER in
        cloudflare)
            configure_cloudflare
            ;;
        cloudfront)
            configure_cloudfront
            ;;
        *)
            print_warning "Unknown CDN provider: $CDN_PROVIDER"
            print_info "Supported providers: cloudflare, cloudfront"
            exit 1
            ;;
    esac

    configure_nextjs_cdn
    create_cache_purge_script

    echo ""
    print_success "CDN configuration complete!"
    echo ""
    echo "Next steps:"
    echo "  1. Review configuration files in config/"
    echo "  2. Apply CDN settings via provider dashboard or API"
    echo "  3. Update DNS CNAME records to point to CDN"
    echo "  4. Test CDN: curl -I https://${DOMAIN}"
    echo "  5. Purge cache after deployment: ./scripts/purge-cdn-cache.sh"
    echo ""
}

# Run main function
main
