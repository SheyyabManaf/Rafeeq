FROM registry.access.redhat.com/ubi8/python-312

# Set work directory
WORKDIR /opt/app-root

# Copy project files
COPY . /opt/app-root

USER root

# Install system build dependencies and UV package manager
RUN dnf -y update && dnf install -y gcc gcc-c++ \
 && pip install uv

# UV environment settings
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

# Install dependencies. Use the lockfile when present, otherwise fall back to
# resolving directly from pyproject.toml so local container builds still work.
RUN --mount=type=cache,target=/.cache/uv \
        if [ -f uv.lock ]; then \
            uv sync --frozen --no-install-project --no-dev; \
        else \
            uv sync --no-install-project --no-dev; \
        fi

# Install the project itself.
RUN --mount=type=cache,target=/.cache/uv \
        if [ -f uv.lock ]; then \
            uv sync --frozen --no-dev; \
        else \
            uv sync --no-dev; \
        fi

# Allow non-root user access
RUN chgrp -R root /opt/app-root/ && chmod -R g+rwx /opt/app-root/

# Expose default port
EXPOSE 8000

USER 1001

# Run the slidegen A2A agent server
CMD ["/opt/app-root/.venv/bin/python", "-m", "app", "--host", "0.0.0.0", "--port", "8000"]
