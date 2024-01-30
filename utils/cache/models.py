from django.db import models

# Create your models here.


try:
    from django_replicated.decorators import use_slave
except:

    def use_slave(fn):
        """dummy fn"""

        def inner(data):
            fn(data)

        return inner
