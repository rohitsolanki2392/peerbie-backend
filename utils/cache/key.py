import logging

from django.db.models import Model
from django.core.cache import cache
from django.conf import settings


logger = logging.getLogger('caching')

#
# Constants
#

SUFFIX_KEY = '#' # This is used to store all known suffixes for an object

VERSIONS = settings.SERIALIZER_VERSIONS


class Key(object):
    """A simple class that wraps key generation"""
    def __init__(self, obj, args, suffix='', version=1):
        """
        Given a Django model generates a suitable cache key for it in the form
        "app_label:model_name:pk".
        """

        if version not in VERSIONS:
            raise ValueError("Invalid version")

        ref_obj = None
        # Fix for serializer caching
        if not isinstance(obj, Model) and len(args) and isinstance(args[0], Model):
            # try:
            #     ref_obj = obj.network or args[0].network
            # except:
            #     pass
            obj = args[0]

        # Make sure we don't step into nonsense land
        if not isinstance(obj, Model):
            raise TypeError("`obj` must be an instance of a Django model")

        self._base = "%s:%s:%s:%s" % (version, obj._meta.app_label, obj._meta.object_name, obj.pk)

        # if ref_obj:
        #     self._base = "%s:%s" %(self._base, ref_obj.pk)

        # if org_obj:
        #     self._base = "%s:%s" % (org_obj.__class__.__name__, self._base)

        self._suffix = suffix
        self._suffix_key = "%s:%s" % (self._base, SUFFIX_KEY)

    #
    # Properties
    #
    @property
    def base(self):
        return self._base

    @property
    def key(self):
        if self._suffix:
            return "%s:%s" % (self._base, self._suffix)
        return self._base

    #
    # Suffix management
    #
    def load_suffixes(self):
        """
        Gets all the known suffixes associated to this key. This is a set of strings.
        """
        return set(cache.get(self._suffix_key, []))

    def save_suffixes(self, value):
        cache.set(self._suffix_key, set(value))

    suffixes = property(load_suffixes, save_suffixes)

    def _push_suffix(self):
        """
        Saves the suffix in the list of known suffixes for this key.
        """
        suffixes = self.suffixes
        if self._suffix:
            suffixes.add(self._suffix)
            self.suffixes = suffixes

    def _pop_suffix(self):
        """
        Deletes the value associated with the current suffix in the cache.
        """
        suffixes = self.suffixes
        if self._suffix in suffixes:
            suffixes.remove(self._suffix)
            self.suffixes = suffixes

    #
    # Value management
    #
    def set(self, value, timeout=300):
        """
        Saves a value to the cache.
        """
        # If we are saving to a suffix, add it to the list of known suffixes
        self._push_suffix()
        cache.set(self.key, value, timeout=timeout)

        # Log action
        # logger.debug("Storing value to key: [%s]", self.key)

    def get(self, default=None):
        """
        Gets a value from the cache, if the value isn't found the value of the
        optional `default` parameter is returned.
        """
        # logger.debug("Fetching value [%s]", self.key)
        return cache.get(self.key, default=default)

    def delete(self, everything=False):
        """
        Removes the value from the cache, removing the suffix from the list of known
        suffixes if one was specified.

        If the optional parameter `everything` is True, then all the suffixes
        associated to the base key will be deleted as well.
        """
        # Remove the suffix from the known suffixes list. Only do this if we
        # are deleting just this suffix, otherwise we'll be wasting effort
        self._pop_suffix()
        to_delete = [self.key]

        # If deleting everything, also remove all other suffixes and the base key
        if everything:
            if not self.base in to_delete:
                to_delete.append(self.base)

            for suffix in self.suffixes:
                to_delete.append("%s:%s" % (self.base, suffix))

            to_delete.append(self._suffix_key)

        # Perform the actual deletion
        for key in to_delete:
            cache.delete(key)

        # Log action
        # logger.debug("Deleted values from keys: [%s]", ",".join(to_delete))


    def exists(self):
        """
        Returns True if a key is already in the cache, False otherwise.
        """
        base = cache.get(self._base, default=None)
        return bool(base or self.suffixes)

    #
    # Serialization, needed for compatibility with Django's cache system
    #
    def __str__(self):
        return self.key

    def __str__(self):
        return self.key

