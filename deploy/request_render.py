"""Manually request a Render deployment of the verified commit; never log credentials."""
import os
import re
import sys
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


def hook_for_commit(hook, commit):
    if not re.fullmatch(r"[a-f0-9]{40}", commit):
        raise ValueError("Expected the full verified Git SHA")
    try:
        url = urlsplit(hook)
        query = parse_qsl(url.query, keep_blank_values=True)
        if (url.scheme != "https" or url.netloc != "api.render.com"
                or not re.fullmatch(r"/deploy/srv-[A-Za-z0-9-]+", url.path)
                or url.fragment or len(query) != 1 or query[0][0] != "key"
                or not query[0][1]):
            raise ValueError()
    except ValueError:
        raise ValueError("Missing or invalid Render deploy hook configuration") from None
    return urlunsplit(url._replace(query=urlencode([*query, ("ref", commit)])))


def main():
    try:
        commit = os.environ.get("GITHUB_SHA", "")
        hooks = {
            name: hook_for_commit(os.environ.get(f"RENDER_{name.upper()}_DEPLOY_HOOK", ""), commit)
            for name in ("web", "worker")
        }
        if hooks["web"] == hooks["worker"]:
            raise ValueError("Render web and worker hooks must be distinct")
        if urlsplit(hooks["web"]).path == urlsplit(hooks["worker"]).path:
            raise ValueError("Render web and worker must target different services")
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    opener = build_opener(NoRedirect())
    requested = []
    for service, url in hooks.items():
        try:
            with opener.open(Request(url, data=b"", method="POST"), timeout=25) as response:
                if not 200 <= response.status < 300:
                    raise OSError()
        except Exception:
            # Never emit the exception: URLs in error messages can contain the deploy key.
            accepted = ", ".join(requested) or "none"
            print(f"{service}: deploy request failed or could not be confirmed. "
                  f"Previously accepted: {accepted}. Check the Render dashboard before retrying.",
                  file=sys.stderr)
            return 1
        requested.append(service)
        print(f"{service}: Render accepted a request for commit {commit}.")
    print("Requests accepted, not deployments verified. Check both Render logs and the app.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
