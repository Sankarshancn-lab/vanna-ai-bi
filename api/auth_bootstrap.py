"""Create the first administrator interactively: python -m api.auth_bootstrap."""

import argparse
import getpass
import sys
import warnings

from api.auth.security import AuthError
from api.auth.settings import load_settings
from api.auth.store import AuthStore


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--username")
    parser.add_argument("--name")
    args = parser.parse_args()
    try:
        store = AuthStore(load_settings())
        username = args.username or input("Administrator username: ")
        display_name = args.name or input("Display name: ")
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            password = getpass.getpass("Password (at least 15 characters): ")
            confirmation = getpass.getpass("Confirm password: ")
        if password != confirmation:
            print("Passwords did not match. No administrator created.", file=sys.stderr)
            return 1
        user = store.bootstrap(username, display_name, password)
        print(f"Administrator created: {user.username}")
        print(f"Identity database: {store.path}")
        print("Sign in through MetricLoom BI. No password has been printed.")
        return 0
    except AuthError as exc:
        print(f"Setup stopped: {exc.message}", file=sys.stderr)
    except (Exception, KeyboardInterrupt):
        print(
            "Setup stopped. Check the identity storage settings "
            "and use an interactive terminal.",
            file=sys.stderr,
        )
    return 1


if __name__ == "__main__":
    sys.exit(main())
