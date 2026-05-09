#!/bin/bash
# Load Testing Script for AURORA-NAV using k6

set -e

# Configuration
TARGET_URL="${TARGET_URL:-http://localhost:8000}"
VIRTUAL_USERS="${VIRTUAL_USERS:-100}"
DURATION="${DURATION:-5m}"
RAMP_UP="${RAMP_UP:-30s}"
OUTPUT_DIR="./load-test-results"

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

# Check if k6 is installed
check_k6() {
    if ! command -v k6 &> /dev/null; then
        print_warning "k6 not found. Installing k6..."

        if [[ "$OSTYPE" == "darwin"* ]]; then
            brew install k6
        elif [[ "$OSTYPE" == "linux-gnu"* ]]; then
            sudo gpg -k
            sudo gpg --no-default-keyring --keyring /usr/share/keyrings/k6-archive-keyring.gpg --keyserver hkp://keyserver.ubuntu.com:80 --recv-keys C5AD17C747E3415A3642D57D77C6C491D6AC1D69
            echo "deb [signed-by=/usr/share/keyrings/k6-archive-keyring.gpg] https://dl.k6.io/deb stable main" | sudo tee /etc/apt/sources.list.d/k6.list
            sudo apt-get update
            sudo apt-get install k6
        else
            print_warning "Please install k6 manually from https://k6.io/docs/getting-started/installation"
            exit 1
        fi
    fi

    print_success "k6 is installed"
}

# Create output directory
mkdir -p ${OUTPUT_DIR}

# Create k6 test script
create_test_script() {
    cat > ${OUTPUT_DIR}/load-test.js << 'EOF'
import http from 'k6/http';
import { check, sleep } from 'k6';
import { Rate, Trend } from 'k6/metrics';

// Custom metrics
const errorRate = new Rate('errors');
const apiLatency = new Trend('api_latency');

// Test configuration
export const options = {
    stages: [
        { duration: '${RAMP_UP}', target: ${VIRTUAL_USERS} },  // Ramp up
        { duration: '${DURATION}', target: ${VIRTUAL_USERS} },  // Stay at peak
        { duration: '30s', target: 0 },   // Ramp down
    ],
    thresholds: {
        http_req_duration: ['p(95)<500', 'p(99)<1000'],
        http_req_failed: ['rate<0.05'],  // Less than 5% errors
        errors: ['rate<0.1'],
    },
};

const BASE_URL = '${TARGET_URL}';

// Sample API credentials (adjust as needed)
const credentials = {
    email: 'admin@aurora-nav.example.com',
    password: 'admin123'
};

export function setup() {
    // Login and get token
    const loginRes = http.post(`${BASE_URL}/api/v1/auth/login`, JSON.stringify(credentials), {
        headers: { 'Content-Type': 'application/json' },
    });

    if (loginRes.status === 200) {
        const token = JSON.parse(loginRes.body).access_token;
        return { token: token };
    }

    return { token: null };
}

export default function(data) {
    const headers = {
        'Content-Type': 'application/json',
    };

    if (data.token) {
        headers['Authorization'] = `Bearer ${data.token}`;
    }

    // Test 1: Health check
    const healthRes = http.get(`${BASE_URL}/health`);
    check(healthRes, {
        'health check status 200': (r) => r.status === 200,
    });

    // Test 2: INS drift simulation
    const insDriftConfig = {
        trajectory: {
            start: [0, 0],
            end: [1000, 0],
            speed: 2.0,
            dt: 0.1
        },
        imu_grade: 'tactical'
    };

    const start = Date.now();
    const insRes = http.post(
        `${BASE_URL}/api/v1/simulations/run/ins-drift`,
        JSON.stringify(insDriftConfig),
        { headers: headers }
    );
    const duration = Date.now() - start;

    const success = check(insRes, {
        'INS simulation status 200': (r) => r.status === 200,
        'INS simulation has results': (r) => {
            try {
                const body = JSON.parse(r.body);
                return body.results !== undefined;
            } catch (e) {
                return false;
            }
        },
    });

    apiLatency.add(duration);
    errorRate.add(!success);

    // Test 3: DVL aiding simulation
    const dvlConfig = {
        trajectory: { dt: 0.1 }
    };

    const dvlRes = http.post(
        `${BASE_URL}/api/v1/simulations/run/dvl-aiding`,
        JSON.stringify(dvlConfig),
        { headers: headers }
    );

    check(dvlRes, {
        'DVL simulation status 200': (r) => r.status === 200,
    });

    sleep(1);  // Think time between requests
}

export function handleSummary(data) {
    return {
        'stdout': textSummary(data, { indent: ' ', enableColors: true }),
        'load-test-summary.json': JSON.stringify(data),
    };
}
EOF

    # Replace variables
    sed -i.bak \
        -e "s|\${TARGET_URL}|${TARGET_URL}|g" \
        -e "s|\${VIRTUAL_USERS}|${VIRTUAL_USERS}|g" \
        -e "s|\${DURATION}|${DURATION}|g" \
        -e "s|\${RAMP_UP}|${RAMP_UP}|g" \
        ${OUTPUT_DIR}/load-test.js

    rm ${OUTPUT_DIR}/load-test.js.bak

    print_success "Test script created"
}

# Run load test
run_test() {
    print_info "Starting load test..."
    print_info "Target: ${TARGET_URL}"
    print_info "Virtual Users: ${VIRTUAL_USERS}"
    print_info "Duration: ${DURATION}"

    k6 run \
        --out json=${OUTPUT_DIR}/results.json \
        --summary-export=${OUTPUT_DIR}/summary.json \
        ${OUTPUT_DIR}/load-test.js

    print_success "Load test completed"
}

# Generate report
generate_report() {
    print_info "Generating report..."

    if [ -f ${OUTPUT_DIR}/summary.json ]; then
        cat > ${OUTPUT_DIR}/report.html << 'EOF'
<!DOCTYPE html>
<html>
<head>
    <title>AURORA-NAV Load Test Report</title>
    <style>
        body { font-family: Arial, sans-serif; margin: 20px; }
        h1 { color: #2c3e50; }
        .metric { padding: 10px; margin: 10px 0; background: #ecf0f1; border-left: 4px solid #3498db; }
        .success { border-left-color: #2ecc71; }
        .warning { border-left-color: #f39c12; }
        .error { border-left-color: #e74c3c; }
        pre { background: #2c3e50; color: #ecf0f1; padding: 15px; overflow-x: auto; }
    </style>
</head>
<body>
    <h1>AURORA-NAV Load Test Report</h1>
    <div class="metric">
        <h3>Test Configuration</h3>
        <p>Target: ${TARGET_URL}</p>
        <p>Virtual Users: ${VIRTUAL_USERS}</p>
        <p>Duration: ${DURATION}</p>
    </div>
    <div class="metric">
        <h3>Results</h3>
        <pre id="results"></pre>
    </div>
    <script>
        fetch('summary.json')
            .then(r => r.json())
            .then(data => {
                document.getElementById('results').textContent = JSON.stringify(data, null, 2);
            });
    </script>
</body>
</html>
EOF
        print_success "Report generated: ${OUTPUT_DIR}/report.html"
    fi
}

# Main execution
main() {
    echo "========================================="
    echo "AURORA-NAV Load Testing"
    echo "========================================="
    echo ""

    check_k6
    create_test_script
    run_test
    generate_report

    echo ""
    print_success "Load testing completed!"
    echo "Results saved to: ${OUTPUT_DIR}/"
    echo "View report: open ${OUTPUT_DIR}/report.html"
}

# Run main function
main
