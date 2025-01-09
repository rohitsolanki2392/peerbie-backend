#!/bin/sh


if ! whoami > /dev/null 2>&1; then
    echo "Adding user with id $(id -u) to /etc/passwd"
    echo "dynamicuser:x:$(id -u):0:Dynamically added user id:${HOME}:/sbin/nologin" >> /etc/passwd
fi

if [ -d "./entrypoint.d" ]; then
    echo "Running scripts in entrypoint.d"
    for x in ./entrypoint.d/*; do
    printf "$x:\n\n"
    $x
    printf "\n"
    done
fi
echo "Running $@"

exec "$@"

# ./entrypoint.d/setup.sh
