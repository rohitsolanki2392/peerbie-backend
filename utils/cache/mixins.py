

class CacheableMixin(object):
    """
    Mixin that allows to define at class level what objects related to the current
    object should be invalidated in the cache when this object gets invalidated.

    The reason to use this is avoiding the definition of a lot of signals to handle
    such cases.
    """
    def get_cache_associated_values(self):
        """
        Override this function to return an iterable containing all the objects that
        should be invalidated from the cache together with this object.
        """
        return []

    def delete_from_cache(self):
        """
        Call this method to delete this object (and all associated objects) from
        the cache.
        """
        # from utils import delete
        # from utils.cache import delete
        from utils.cache import delete
        delete(self)

    def save(self):
        from utils.helpers import update_visible_users
        update_visible_users(self)
        # return super(CacheableMixin, self).save(*args, **kwargs) 
