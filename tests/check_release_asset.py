import hashlib
import re
from urllib.request import urlopen

from validate_feed import FEED_PATH, load_json


RELEASE_ORIGIN = "https://github.com/lgtvinh/braney-zalo-consultation-updates/releases/download/"
MAX_ZIP_BYTES = 100 * 1024 * 1024


def main():
    release = load_json(FEED_PATH)["release"]
    if release is None:
        print("Feed has no client package to check.")
        return
    url = release["package_url"]
    relative_url = url.removeprefix(RELEASE_ORIGIN)
    if relative_url == url:
        print("::notice::The package is hosted outside this repository; download verification was skipped.")
        return
    expected_path = re.escape("v" + release["version"]) + r"/[A-Za-z0-9._+-]+\.zip"
    if not re.fullmatch(expected_path, relative_url):
        raise SystemExit("Package URL must point to a ZIP under the matching version tag.")

    digest = hashlib.sha256()
    total = 0
    with urlopen(url, timeout=30) as response:
        if response.status != 200:
            raise SystemExit(f"Public ZIP returned HTTP {response.status}.")
        while chunk := response.read(64 * 1024):
            total += len(chunk)
            if total > MAX_ZIP_BYTES:
                raise SystemExit("Public ZIP exceeds the validation size limit.")
            digest.update(chunk)
    if digest.hexdigest() != release["package_sha256"]:
        raise SystemExit("Public ZIP SHA-256 does not match the update feed.")
    print(f"Verified public client ZIP {release['version']} ({total} bytes).")


if __name__ == "__main__":
    main()
