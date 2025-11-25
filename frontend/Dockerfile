# Frontend Dockerfile for AURORA-NAV Enterprise (Development)

FROM node:18-alpine

RUN apk add --no-cache libc6-compat
WORKDIR /app

# Copy package files
COPY package.json package-lock.json* ./

# Install dependencies
RUN npm install

# Copy source code
COPY . .

ENV NEXT_TELEMETRY_DISABLED 1

EXPOSE 3000

# Default command (overridden by docker-compose in dev)
CMD ["npm", "run", "dev"]
