"""Writes the iPhone install file for a given page address. Run: python tools/make_profile.py https://.../ out.mobileconfig"""
import plistlib, sys, uuid
from pathlib import Path
url, out = sys.argv[1], sys.argv[2]
assert url.startswith("https://")
url = url.rstrip("/") + "/"
uid = lambda s: str(uuid.uuid5(uuid.NAMESPACE_URL, url + s)).upper()
clip = {"PayloadType": "com.apple.webClip.managed", "PayloadVersion": 1, "PayloadIdentifier": "local.mineralwatch.live.webclip", "PayloadUUID": uid("clip"), "PayloadDisplayName": "Mineral Watch icon",
        "URL": url, "Label": "Mineral Watch", "Icon": (Path(__file__).resolve().parent.parent / "icons" / "180.png").read_bytes(), "IsRemovable": True, "FullScreen": True, "Precomposed": True}
plistlib.dump({"PayloadType": "Configuration", "PayloadVersion": 1, "PayloadIdentifier": "local.mineralwatch.live", "PayloadUUID": uid("profile"), "PayloadDisplayName": "Mineral Watch",
               "PayloadDescription": "Adds a Mineral Watch icon to the Home Screen. It opens a web page and changes no other setting.", "PayloadRemovalDisallowed": False, "PayloadContent": [clip]}, open(out, "wb"))
