from __future__ import with_statement
import os
from fabric.api import (
    sudo,
    local,
    env,
    require,
    open_shell,
    run,
    cd,
    prefix,
    roles,
    parallel,
)
from fabric.colors import red, green
from contextlib import contextmanager as _contextmanager

from fabric.contrib import django

django.settings_module("peerbie.settings")
from django.conf import settings

FAB_CONF = getattr(settings, "FAB_CONF")


# environment constants
env.root = os.path.abspath(os.path.dirname(__file__))
env.assets_dir = os.path.join(env.root, "assets")
env.production = False
env.virtualenv_name = "backend"
env.roledefs = FAB_CONF["servers"]


#
# Environment setup
#
def env_common():
    env.user = "peerbie"
    env.dest_path = "/home/peerbie/peerbie_upgrade/"
    env.deployment = os.path.join(env.dest_path, "deployment")
    env.socket = os.path.join(env.deployment, "wsgi.sock")
    env.wsgi_script = "wsgi"
    env.activate = "/home/%(user)s/.venv/bin/activate" % env
    env.log = "/var/log/nginx/api_ssl.log"


def production():
    env_common()
    env.site_url = "http://api1.peerbie.com"
    env.hosts = ["api1.peerbie.com"]
    env.production = True
    # print "host is ", env.host, FAB_CONF['prod_passwords'].get(env.host)
    # env.passwords = FAB_CONF['prod_password']
    env.password = FAB_CONF["prod_passwords"].get(env.host)


def staging():
    env_common()
    env.site_url = "http://staging.peerbie.com/"
    env.hosts = ["staging.peerbie.com"]
    env.production = True
    # env.password = FAB_CONF['staging_password']
    env.password = FAB_CONF["staging_passwords"].get(env.host)


def dev():
    env_common()
    env.site_url = "http://staging1.andoneapp.com/"
    env.hosts = ["staging1.andoneapp.com"]
    env.production = False
    # env.roledefs = FAB_DEV_CONF['servers']
    # env.password = FAB_DEV_CONF['password']


#
# Utilities
#
def clean_pyc():
    local('find . -name "*.pyc" -exec rm {} \;')


def _happy():
    print(green("Site seems to be working."))


def _sad():
    print(red("OMFG! The site doesn't seem to be working!!!"))


def ssh():
    open_shell()


@_contextmanager
def virtualenv():
    with cd(env.dest_path):
        with prefix("source %(activate)s" % env):
            yield


#
# Continuous deployment
#
def test():
    """Runs all the test suites for the project"""
    local("python %(root)s/manage.py test --noinput --traceback" % env)


def prepare():
    check()


def check():
    """Check that the home page of the site returns an HTTP 200."""
    require("site_url")

    print("Checking site status...")
    if not "200 OK" in local('curl --silent -I "%s"' % env.site_url, capture=True):
        _sad()
    else:
        _happy()


def push():
    """Pushes changes to remote repo, pulls them from the deployment server
    and performs any actions necessary"""
    require("dest_path")
    local("git push")

    with cd(env.dest_path):
        run("git pull")

    production_restart()


def tail_log():
    sudo("tail -fn 20 %(log)s" % env)


def requirements():
    require("dest_path")

    with virtualenv():
        run("pip install -r requirements.txt")


def migrate():
    require("dest_path")

    # with virtualenv():
    #     # Apply old migrations
    #     run('cd migrations; python manage.py upgrade')

    with virtualenv():
        # Apply Alembic migrations
        run("alembic upgrade head")


# Restrict the function to the 'application' role
# @parallel
@roles("production")
def prod_deploy():
    production()
    log_file_permission_reset()

    require("dest_path")
    with cd(env.dest_path):
        run("git pull")
    #
    # with virtualenv():
    #     run('pip install jsonschema')

    with virtualenv():
        run("python manage.py migrate")

    production_restart()


@parallel
@roles("staging")
def staging_deploy():
    staging()
    log_file_permission_reset()

    require("dest_path")
    with cd(env.dest_path):
        run("git pull")

    with virtualenv():
        run("python manage.py migrate")
    production_restart()


@parallel
# @roles('application')
def deploy_with_migrate(server):
    if server == "prod":
        prod_deploy(server)
        staging_deploy(server)

    with virtualenv():
        # Apply Alembic migrations
        run("alembic upgrade head")

    production_restart()


@roles("application")
def cache_server(command):
    staging()
    sudo("service memcached %s" % command)


#
# Server-side commands
#
def _servers(command):
    if env.production:
        sudo("systemctl %s wsgi-api" % command)
        sudo("service nginx %s" % command)
        sudo("service celeryd %s" % command)
        sudo("service memcached %s" % command)


def production_stop():
    _servers("stop")


def production_start():
    """Restart Apache instance on the servers"""
    _servers("start")


def production_restart():
    _servers("restart")


def log_file_permission_reset():
    if env.production:
        sudo("chmod 777 /var/log/peerbie/api.log")


#
# Development time commands
#
def devserver():
    production_stop()
    local("python %(root)s/manage.py runserver_plus 0.0.0.0:8000" % env)


def celery():
    local("python %(root)s/manage.py celeryd -B -l debug" % env)


def backup():
    from datetime import datetime

    require("backup_dir")

    bits = {
        "backup_dir": env.backup_dir,
        "filename": datetime.utcnow().strftime("backend-%Y%m%d_%H%M.zip"),
    }
    local("git archive HEAD --format=zip -9 -o %(backup_dir)s/%(filename)s" % bits)
