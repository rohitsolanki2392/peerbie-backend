# Dockerfile

FROM python:3.9-slim-buster

RUN apt-get update && apt-get install curl vim -y --no-install-recommends --fix-missing
RUN apt install build-essential python3-dev zlib1g-dev libjpeg-dev libgeos-dev libncurses5-dev libgdal-dev  -y --no-install-recommends --fix-missing
RUN apt install libgdbm-dev libnss3-dev libxml2-dev libxslt-dev libssl-dev libreadline-dev  -y --no-install-recommends --fix-missing
RUN apt install libffi-dev libsqlite3-dev wget libbz2-dev pkg-config libxml2-dev libxmlsec1-dev libxmlsec1-openssl -y --no-install-recommends --fix-missing

# RUN sudo apt-get install -y build-essential python3-dev python-setuptools libevent-dev libxml2-dev libxslt1-dev zlib1g-dev libjpeg-dev libgeos-dev libpq5 libpq-dev

RUN useradd -m user -u 4711 -g 0

RUN chmod g=u /etc/passwd


RUN pip install --upgrade pip setuptools wheel gunicorn

# Configuring poetry

# Copying requirements of a project
COPY --chown=user:root requirements.txt /home/user/
WORKDIR /home/user/

# Install dependencies
RUN pip install -U pip setuptools && pip install -r requirements.txt && pip install PyJWT==1.7.1

COPY --chown=user:root . /home/user/


STOPSIGNAL SIGTERM

RUN chmod -R g+w /home/user \
    && { chmod -f +x /home/user/manage.py || true; } \
    && { chmod -f +x -R /home/user/entrypoint.d || true; }

RUN chmod -f +x -R /home/user/deployment/scripts/entrypoint.sh
RUN chmod -f +x -R /home/user/deployment/scripts/run.sh

USER user


ENV HOME=/home/user PYTHONUNBUFFERED=1 

EXPOSE 8000

ENTRYPOINT ["./deployment/scripts/entrypoint.sh"]

CMD ./deployment/scripts/run.sh
