# Stage 1: Build stage
FROM python:3.9-slim-bullseye AS builder

# Install necessary dependencies
RUN apt-get update && apt-get install -y --no-install-recommends --fix-missing \
    build-essential python3-dev zlib1g-dev libjpeg-dev libgeos-dev \
    libncurses5-dev libgdal-dev libgdbm-dev libnss3-dev libxml2-dev libxslt-dev \
    libssl-dev libreadline-dev libffi-dev libsqlite3-dev wget libbz2-dev \
    pkg-config libxmlsec1-dev libxmlsec1-openssl git && \
    apt-get clean && rm -rf /var/lib/apt/lists/*

# Create a user
RUN useradd -m user -u 4711 -g 0 && \
    chmod g=u /etc/passwd

# Upgrade pip and install essential Python packages
RUN pip install --upgrade pip setuptools wheel

# Copy requirements file and install dependencies
COPY requirements.txt /home/user/requirements.txt
WORKDIR /home/user
RUN pip install -r requirements.txt && pip install PyJWT==1.7.1
COPY --chown=user:root . /home/user/

RUN apt remove --auto-remove git -y

# Stage 2: Final stage
FROM python:3.9-slim-bullseye

# Copy only the necessary artifacts from the build stage
COPY --from=builder /usr/local/lib/python3.9 /usr/local/lib/python3.9
COPY --from=builder /usr/local/bin /usr/local/bin
COPY --from=builder /usr/lib/ /usr/lib/
COPY --from=builder /home/user /home/user

RUN apt update && apt install -y libgdal-dev && apt-get clean

# Create a user
RUN useradd -m user -u 4711 -g 0 && \
    chmod g=u /etc/passwd

# Set up file permissions
RUN chmod -R g+w /home/user && \
    { chmod -f +x /home/user/manage.py || true; } && \
    { chmod -f +x -R /home/user/entrypoint.d || true; } && \
    chmod -f +x -R /home/user/deployment/scripts/entrypoint.sh && \
    chmod -f +x -R /home/user/deployment/scripts/run.sh

# Switch to the new user
USER user

# Set environment variables
ENV HOME=/home/user PYTHONUNBUFFERED=1 
WORKDIR /home/user
# Expose the application port
EXPOSE 8000

# Define the entrypoint and command
ENTRYPOINT ["./deployment/scripts/entrypoint.sh"]
CMD ["./deployment/scripts/run.sh"]
