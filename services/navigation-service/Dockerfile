FROM python:3.11-slim

WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy shared libraries
COPY services/shared /app/services/shared

# Copy service code
COPY services/navigation-service/app /app/app

# Expose port
EXPOSE 8002

# Run service
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8002"]
