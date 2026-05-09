#!/bin/bash
# Configure Monitoring Alerts for AURORA-NAV
# Sets up Prometheus alerts, Alertmanager routing, and notification channels

set -e

# Configuration
NAMESPACE="${NAMESPACE:-aurora-nav}"
SLACK_WEBHOOK="${SLACK_WEBHOOK:-}"
PAGERDUTY_KEY="${PAGERDUTY_KEY:-}"
EMAIL_TO="${EMAIL_TO:-team@aurora-nav.example.com}"
EMAIL_FROM="${EMAIL_FROM:-alerts@aurora-nav.example.com}"
SMTP_HOST="${SMTP_HOST:-smtp.gmail.com}"
SMTP_PORT="${SMTP_PORT:-587}"
SMTP_USER="${SMTP_USER:-}"
SMTP_PASSWORD="${SMTP_PASSWORD:-}"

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

# Create Alertmanager configuration with notification channels
create_alertmanager_config() {
    print_info "Creating Alertmanager configuration..."

    cat > monitoring/alertmanager.yml << EOF
global:
  resolve_timeout: 5m
  smtp_smarthost: '${SMTP_HOST}:${SMTP_PORT}'
  smtp_from: '${EMAIL_FROM}'
  smtp_auth_username: '${SMTP_USER}'
  smtp_auth_password: '${SMTP_PASSWORD}'
  smtp_require_tls: true

route:
  group_by: ['alertname', 'cluster', 'service']
  group_wait: 10s
  group_interval: 10s
  repeat_interval: 12h
  receiver: 'default'

  routes:
    # Critical alerts go to PagerDuty and Slack
    - match:
        severity: critical
      receiver: 'critical-alerts'
      continue: true

    # Warning alerts go to Slack and email
    - match:
        severity: warning
      receiver: 'warning-alerts'

receivers:
  # Default receiver (email)
  - name: 'default'
    email_configs:
      - to: '${EMAIL_TO}'
        headers:
          Subject: '[AURORA-NAV] {{ .GroupLabels.alertname }}'

  # Critical alerts
  - name: 'critical-alerts'
    email_configs:
      - to: '${EMAIL_TO}'
        headers:
          Subject: '[CRITICAL] AURORA-NAV Alert'
EOF

    # Add Slack configuration if webhook provided
    if [ -n "$SLACK_WEBHOOK" ]; then
        cat >> monitoring/alertmanager.yml << EOF
    slack_configs:
      - api_url: '${SLACK_WEBHOOK}'
        channel: '#aurora-alerts'
        title: '🚨 Critical Alert: {{ .GroupLabels.alertname }}'
        text: '{{ range .Alerts }}{{ .Annotations.summary }}\n{{ .Annotations.description }}\n{{ end }}'
EOF
    fi

    # Add PagerDuty configuration if key provided
    if [ -n "$PAGERDUTY_KEY" ]; then
        cat >> monitoring/alertmanager.yml << EOF
    pagerduty_configs:
      - service_key: '${PAGERDUTY_KEY}'
        description: '{{ .GroupLabels.alertname }}: {{ .Annotations.summary }}'
EOF
    fi

    # Add warning receiver
    cat >> monitoring/alertmanager.yml << EOF

  # Warning alerts
  - name: 'warning-alerts'
    email_configs:
      - to: '${EMAIL_TO}'
        headers:
          Subject: '[WARNING] AURORA-NAV Alert'
EOF

    if [ -n "$SLACK_WEBHOOK" ]; then
        cat >> monitoring/alertmanager.yml << EOF
    slack_configs:
      - api_url: '${SLACK_WEBHOOK}'
        channel: '#aurora-warnings'
        title: '⚠️  Warning: {{ .GroupLabels.alertname }}'
        text: '{{ range .Alerts }}{{ .Annotations.summary }}\n{{ end }}'
EOF
    fi

    # Add inhibition rules
    cat >> monitoring/alertmanager.yml << EOF

inhibit_rules:
  # Suppress all alerts if service is down
  - source_match:
      severity: 'critical'
      alertname: 'BackendDown'
    target_match:
      service: 'backend'
    equal: ['instance']

  # Suppress connection pool alerts if database is down
  - source_match:
      alertname: 'DatabaseDown'
    target_match:
      alertname: 'DatabaseConnectionPoolHigh'
    equal: ['instance']
EOF

    print_success "Alertmanager configuration created"
}

# Test alert configuration
test_alerts() {
    print_info "Testing alert configuration..."

    # Send test alert
    if command -v amtool &> /dev/null; then
        amtool alert add \
            alertname="TestAlert" \
            severity="warning" \
            summary="This is a test alert from AURORA-NAV setup" \
            description="If you receive this, alerting is configured correctly" \
            --alertmanager.url=http://localhost:9093 || true

        print_success "Test alert sent (check your notification channels)"
    else
        print_warning "amtool not found. Skipping alert test."
        print_info "Install with: go install github.com/prometheus/alertmanager/cmd/amtool@latest"
    fi
}

# Create monitoring dashboard configurations
create_grafana_dashboards() {
    print_info "Creating Grafana dashboard configurations..."

    mkdir -p monitoring/grafana/dashboards

    # Backend dashboard
    cat > monitoring/grafana/dashboards/backend-dashboard.json << 'EOF'
{
  "dashboard": {
    "title": "AURORA-NAV Backend Metrics",
    "panels": [
      {
        "title": "Request Rate",
        "targets": [
          {
            "expr": "rate(http_requests_total[5m])",
            "legendFormat": "{{method}} {{endpoint}}"
          }
        ]
      },
      {
        "title": "Error Rate",
        "targets": [
          {
            "expr": "rate(http_requests_total{status=~\"5..\"}[5m])",
            "legendFormat": "5xx Errors"
          }
        ]
      },
      {
        "title": "Response Time (p95)",
        "targets": [
          {
            "expr": "histogram_quantile(0.95, rate(http_request_duration_seconds_bucket[5m]))",
            "legendFormat": "95th percentile"
          }
        ]
      },
      {
        "title": "Database Connections",
        "targets": [
          {
            "expr": "sqlalchemy_pool_connections_total",
            "legendFormat": "Active Connections"
          }
        ]
      }
    ]
  }
}
EOF

    print_success "Grafana dashboards created"
}

# Create Slack notification templates
create_slack_templates() {
    if [ -z "$SLACK_WEBHOOK" ]; then
        print_info "Skipping Slack templates (no webhook configured)"
        return
    fi

    print_info "Creating Slack notification templates..."

    cat > monitoring/slack-templates.tmpl << 'EOF'
{{ define "slack.title" }}
[{{ .Status | toUpper }}{{ if eq .Status "firing" }}:{{ .Alerts.Firing | len }}{{ end }}] {{ .GroupLabels.alertname }}
{{ end }}

{{ define "slack.text" }}
{{ range .Alerts }}
*Alert:* {{ .Annotations.summary }}
*Description:* {{ .Annotations.description }}
*Severity:* {{ .Labels.severity }}
*Instance:* {{ .Labels.instance }}
{{ end }}
{{ end }}
EOF

    print_success "Slack templates created"
}

# Create alert test suite
create_alert_tests() {
    print_info "Creating alert test suite..."

    cat > scripts/test-alerts.sh << 'EOF'
#!/bin/bash
# Test suite for AURORA-NAV alerts

ALERTMANAGER_URL="${ALERTMANAGER_URL:-http://localhost:9093}"

test_alert() {
    local alertname=$1
    local severity=$2
    local summary=$3

    echo "Testing alert: $alertname"

    curl -X POST "$ALERTMANAGER_URL/api/v1/alerts" \
        -H "Content-Type: application/json" \
        -d "[{
            \"labels\": {
                \"alertname\": \"$alertname\",
                \"severity\": \"$severity\",
                \"instance\": \"test-instance\"
            },
            \"annotations\": {
                \"summary\": \"$summary\",
                \"description\": \"This is a test alert\"
            }
        }]"

    echo ""
}

# Test critical alerts
test_alert "BackendDown" "critical" "Backend service is down (TEST)"
sleep 2

# Test warning alerts
test_alert "HighResponseTime" "warning" "API response time is high (TEST)"
sleep 2

# Test info alerts
test_alert "DeploymentComplete" "info" "New deployment completed (TEST)"

echo "✓ Test alerts sent. Check your notification channels."
EOF

    chmod +x scripts/test-alerts.sh

    print_success "Alert test suite created"
}

# Main execution
main() {
    echo "========================================="
    echo "AURORA-NAV Monitoring Alerts Setup"
    echo "========================================="
    echo ""

    echo "Configuration:"
    echo "  Email: ${EMAIL_TO}"
    echo "  Slack: ${SLACK_WEBHOOK:-Not configured}"
    echo "  PagerDuty: ${PAGERDUTY_KEY:-Not configured}"
    echo ""

    create_alertmanager_config
    create_grafana_dashboards
    create_slack_templates
    create_alert_tests

    echo ""
    print_success "Monitoring alerts setup complete!"
    echo ""
    echo "Next steps:"
    echo "  1. Review alertmanager.yml configuration"
    echo "  2. Deploy monitoring stack: docker-compose -f monitoring/docker-compose.monitoring.yml up -d"
    echo "  3. Access Prometheus: http://localhost:9090"
    echo "  4. Access Grafana: http://localhost:3001 (admin/admin)"
    echo "  5. Access Alertmanager: http://localhost:9093"
    echo "  6. Test alerts: ./scripts/test-alerts.sh"
    echo ""
}

# Run main function
main
