"""Production Gunicorn WSGI server configuration for ReviewX."""
import multiprocessing
import os

# Binding & workers
bind = os.getenv("GUNICORN_BIND", "0.0.0.0:8000")
workers = int(os.getenv("GUNICORN_WORKERS", str(min(max(multiprocessing.cpu_count(), 2), 4))))
worker_class = "sync"

# Timeouts & keep-alive
timeout = int(os.getenv("GUNICORN_TIMEOUT", "60"))
graceful_timeout = int(os.getenv("GUNICORN_GRACEFUL_TIMEOUT", "30"))
keepalive = int(os.getenv("GUNICORN_KEEPALIVE", "5"))

# Recycle workers periodically to prevent slow memory growth
max_requests = int(os.getenv("GUNICORN_MAX_REQUESTS", "1000"))
max_requests_jitter = int(os.getenv("GUNICORN_MAX_REQUESTS_JITTER", "100"))

# Logging to stdout/stderr for container log drivers
accesslog = "-"
errorlog = "-"
loglevel = os.getenv("GUNICORN_LOG_LEVEL", "info")
access_log_format = '%(h)s %(l)s %(u)s %(t)s "%(r)s" %(s)s %(b)s "%(f)s" %(D)sus'

# Reverse-proxy awareness (Nginx forwards X-Forwarded-Proto / X-Forwarded-For)
forwarded_allow_ips = os.getenv("GUNICORN_FORWARDED_ALLOW_IPS", "*")
proxy_protocol = False

# Process naming & safety
proc_name = "reviewx-api"
capture_output = True
preload_app = False
