# Stage 1: Base image
FROM python:3.11-slim

# Install Node.js directly into the image
RUN apt-get update && apt-get install -y nodejs npm

# Set working directory
WORKDIR /app

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Start the application server
CMD ["python3", "agent.py"]
