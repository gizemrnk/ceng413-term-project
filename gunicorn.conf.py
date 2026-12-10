"""Gunicorn settings. Every value can be tuned with environment variables.

Defaults are small so the app fits the VibeHub resource limits.
"""

import os


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


# Listen on all interfaces: inside the container this is required for traffic
# from the platform to reach the app.
bind = f"0.0.0.0:{_int('PORT', 8080)}"
worker_class = "gthread"
workers = _int("WEB_CONCURRENCY", 2)
threads = _int("GUNICORN_THREADS", 4)
timeout = _int("GUNICORN_TIMEOUT", 30)
# On SIGTERM Gunicorn stops accepting connections and gives in-flight requests
# up to 20 seconds to finish before workers are stopped.
graceful_timeout = _int("GUNICORN_GRACEFUL_TIMEOUT", 20)
keepalive = 5
# Restart workers now and then to keep memory use flat.
max_requests = _int("GUNICORN_MAX_REQUESTS", 1000)
max_requests_jitter = 100
# Worker heartbeat files in memory (Gunicorn's advice for containers). Only
# Gunicorn uses this directory; the app never writes temporary files.
SHM_DIR = "/dev/shm"  # nosec B108
worker_tmp_dir = SHM_DIR if os.path.isdir(SHM_DIR) else None
# The runtime control socket (gunicornc) is not used, and the non-root user has
# no writable home directory for it.
control_socket_disable = True
accesslog = "-"
errorlog = "-"
loglevel = os.environ.get("LOG_LEVEL", "info").lower()
