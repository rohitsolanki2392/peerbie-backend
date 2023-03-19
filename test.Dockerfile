FROM python:3.8-buster
RUN apt-get update && apt-get install nginx vim -y --no-install-recommends
RUN apt-get install -y pkg-config libxml2-dev libxmlsec1-dev libxmlsec1-openssl
RUN apt-get install -y gdal-bin \
    && ln -s /usr/lib/libproj.so.15 /usr/lib/libproj.so \
    && ln -s /usr/lib/libgdal.so.20 /usr/lib/libgdal.so \
    && ln -s /usr/lib/libgeos_c.so.1 /usr/lib/libgeos_c.so 


#COPY docker/nginx.default /etc/nginx/sites-available/default
#RUN ln -sf /dev/stdout /var/log/nginx/access.log \
#    && ln -sf /dev/stderr /var/log/nginx/error.log

# copy source and install dependencies
RUN mkdir -p /app
RUN mkdir -p /app/pip_cache
RUN mkdir -p /app/peerbie
COPY .pip_cache /app/pip_cache/
COPY . /app/peerbie/
WORKDIR /app/peerbie/
RUN pip install -r /app/peerbie/requirements_dev.txt --cache-dir /opt/app/pip_cache
RUN pip install gunicorn
RUN pip install redis
RUN chown -R www-data:www-data /opt/app
