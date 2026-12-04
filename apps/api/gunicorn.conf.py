import os
bind = f"0.0.0.0:{os.environ.get('PORT', '8000')}"
workers = int(os.environ.get("WEB_CONCURRENCY", "2")); threads = 2; timeout = 30; graceful_timeout = 20
max_requests = 1000; max_requests_jitter = 100; accesslog = "-"; errorlog = "-"
forwarded_allow_ips = "*"   # behind the platform load balancer only
