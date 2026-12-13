"""One disposable calculation for the web application."""
import json
import sys

from .application import calculate


if __name__ == "__main__":
    if sys.platform.startswith("linux"):
        import resource
        limit = 768 * 1024**2
        _, hard = resource.getrlimit(resource.RLIMIT_AS)
        resource.setrlimit(resource.RLIMIT_AS, (min(limit, hard) if hard > 0 else limit, hard))
    try:
        answer = calculate(json.load(sys.stdin.buffer))
    except (ValueError, ArithmeticError, RecursionError) as err:
        answer = {"error": str(err)}
    print(json.dumps(answer))
