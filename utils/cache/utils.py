import logging

from django.core.cache import cache

from .key import Key


logger = logging.getLogger("caching")

#
# High level functionality
#


def set(obj, value, suffix="", timeout=300):
    """
    Stores an object in the cache.
    """
    key = Key(obj, suffix=suffix)
    key.set(value, timeout=timeout)


def delete(*args):
    """
    Removes the object (or objects) passed as argument from the cache.
    """
    # from mixins import CacheableMixin
    from utils.cache.mixins import CacheableMixin
    from builtins import set

    # First generate a list of objects to be deleted
    to_delete = set()

    for obj in args:
        to_delete.add(obj)

        if isinstance(obj, CacheableMixin):
            to_delete.update(obj.get_cache_associated_values())

    # Delete the objects
    for obj in to_delete:
        try:
            Key(obj).delete(everything=True)
        except:
            logger.debug("Error while removing '%s' from the cache", str(obj))


def exists(obj):
    """
    Checks if an object is in the cache.
    """
    key = Key(obj)
    return key.exists()


#
# Decorators
#


def cached(func=None, timeout=900, version=1):
    """
    Decorates a method or property in a model to automatically perform caching
    of the results.

    Accepts one optional argument:
        timeout: an optional timeout
    """

    # This is the actual decorator
    def decorated(func):
        def wrapped(self, *args, **kwargs):
            # Generate the key
            key = Key(self, args, suffix=func.__name__, version=version)

            # Cache the result if not already there
            value = key.get()
            if value is None:
                # logger.debug("Cached property wasn't there. Regenerating. %s" % key)
                value = func(self, *args, **kwargs)
                key.set(value, timeout=timeout)

            # Finally return the value of the call
            return value

        return wrapped

    # The decorator was called with arguments
    if func is None:

        def decorator(func):
            return decorated(func)

        return decorator

    # The decorator was called without arguments
    return decorated(func)


def get_data_from_cache(key):
    return cache.get(key)


def set_data_to_cache(key, value, expiry=None):
    return cache.set(key, value, expiry)
