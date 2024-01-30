import logging

logger = logging.getLogger("debug")


class HardcoreDebugger(object):
    """Prints out every single piece of data sent in a request"""

    def process_request(self, request):
        print(
            "HDEBUG:%s: " % request.method,
            request.POST if request.method == "POST" else request.GET,
        )
        return None


class LoggingDebugger(object):
    """Prints out debugging information to the log"""

    def process_response(self, request, response):
        log_format = "[%s] %s %s\n[%s]"
        log_args = [
            request.method,
            request.path,
            request.POST if request.method == "POST" else request.GET,
            response.status_code,
        ]

        # If there's an error result, display it
        if (response.status_code > 300) and (response.status_code not in (404, 500)):
            log_format += " %s"
            log_args.append(response.content)

        logger.debug(log_format, *log_args)

        return response

    def process_exception(self, request, exc):
        log_format = "[%s] %s %s\n[Exception: %s] %s"
        log_args = [
            request.method,
            request.path,
            request.POST if request.method == "POST" else request.GET,
            exc.__class__.__name__,
            exc.message,
        ]

        logger.debug(log_format, *log_args, exc_info=exc)

        return None
