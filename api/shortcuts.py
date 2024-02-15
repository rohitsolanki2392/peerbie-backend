from rest_framework.response import Response


class Success(Response):
    __default_status__ = 200

    def __init__(self, content="", headers=None):
        super(Success, self).__init__(self.__default_status__, content, headers)


class MovedPermanently(Success):
    __default_status__ = 301

    def __init__(self, where, headers={}):
        headers.update({"Location": where})
        super(MovedPermanently, self).__init__(headers=headers)
