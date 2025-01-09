#!/bin/sh

./manage.py collectstatic --noinput
# ./manage.py migrate --noinput
max_attempts=10
attempt=1

while [ "$attempt" -le "$max_attempts" ]; do
    if ./manage.py migrate --noinput 2>&1; then
        echo "Migration successful"
        exit 0
    else
        echo "Migration is in progress or failed (Attempt $attempt)"
        attempt=$((attempt + 1))
        sleep 4
    fi
done

echo "Maximum attempts reached. Migration failed."
exit 1

