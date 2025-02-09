

exec gunicorn -b 0.0.0.0:8000 --workers=3 \
    --worker-class=gevent \
    --worker-tmp-dir /dev/shm \
    --log-file=- \
    peerbie.wsgi