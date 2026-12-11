"""One bounded retry of transient transport failures, never auth/status/schema failures."""
import time
import urllib.error

def transient(exc):
    if isinstance(exc,urllib.error.HTTPError):
        return exc.code in (500,502,503,504) and not (exc.headers and exc.headers.get("Retry-After"))
    return isinstance(exc,(TimeoutError,urllib.error.URLError,ConnectionError))

def once(call,sleep=time.sleep):
    try:return call()
    except Exception as exc:
        if not transient(exc):raise
        sleep(1)
        return call()
