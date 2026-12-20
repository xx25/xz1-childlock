#!/bin/bash
# Download official Olympus / OM System camera firmware from the manufacturer's update server, from Linux.
#
# usage: tools/get-firmware.sh MODEL_CODE OUTDIR [--accept-license]
#   MODEL_CODE  the camera's update code, e.g. E071 for the XZ-1 (see docs/firmware-update-linux.md)
#
# The server endpoint is undocumented and may stop working at any time. Unofficial; see docs/legal.md.
# --accept-license means: I have read the licence agreement the server returns, and I accept it.
#
# It asks the same server the official Windows/Mac updater asks, shows the manufacturer's licence agreement
# (you must accept it, exactly as in the official tool), downloads the file and writes it to OUTDIR together
# with an SD-card-ready copy OUTDIR/sdcard/DCOLYMP/<MODEL>9999.BIN.
set -euo pipefail

code=${1:?usage: get-firmware.sh MODEL_CODE OUTDIR [--accept-license]}
out=${2:?usage: get-firmware.sh MODEL_CODE OUTDIR [--accept-license]}
accept=${3:-}
[[ $code =~ ^[A-Z][0-9]{3}$ ]] || { echo "model code must look like E071" >&2; exit 2; }
mkdir -p "$out"
reply=$(mktemp)
trap 'rm -f "$reply"' EXIT

curl --fail --silent --show-error --max-time 30 --user-agent "Olympus" \
  --header "Content-Type: text/xml; Charset=UTF-8" --output "$reply" --data @- \
  https://fw01.om-digitalsolutions.net/ww_inform/fcache.do <<XML
<?xml version="1.0"?>
<firmware_demand><revision>0001</revision><mac_address>00-00-00-00-00-00</mac_address><time>$(date +%Y%m%d%H%M%S)</time><language>ENU</language><application>FWUT</application><type>0000</type><version>00005000</version><os>WIN</os><country_code>0001</country_code><hardwares><firmup_mode>0</firmup_mode><hardware_info><hard_code>OLY${code}000000000</hard_code><firmware_version>00001000</firmware_version><serial_no>000000000</serial_no></hardware_info></hardwares></firmware_demand>
XML

python3 -I - "$reply" "$out" "$code" "$accept" <<'PY'
import hashlib, html, os, re, sys, urllib.parse, urllib.request
reply, out, code, accept = sys.argv[1:5]
t = open(reply, encoding="utf-8").read()
def tag(name, s=t):
    m = re.search(rf"<{name}>(.*?)</{name}>", s, re.S)
    return html.unescape(m.group(1)) if m else None
info = tag("firmware_info")
if not info:
    sys.exit(f"the server knows no firmware for model code {code}")
name, url, size = os.path.basename(tag("file_name", info) or ""), tag("url", info) or "", int(tag("file_size", info))
if not re.fullmatch(r"[A-Za-z0-9_.-]+\.BIN", name, re.I):
    sys.exit(f"unexpected file name from server: {name!r}")
if urllib.parse.urlparse(url).scheme != "https":
    sys.exit("server did not return an https download address; nothing downloaded")
print(f"model {tag('model_name', info)}  version {tag('version', info)}  released {tag('up_date', info)}  "
      f"file {name} ({size} bytes)")
lic = (tag("license_agreement") or "").replace("\\n", "\n").strip()
if not lic:
    sys.exit("the server sent no licence agreement; refusing to download without showing one")
print("\n" + lic + "\n")
if accept != "--accept-license":
    try:
        tty = open("/dev/tty", "r+")
    except OSError:
        sys.exit("no terminal: run again with --accept-license to accept the licence above")
    tty.write("Accept the licence agreement above? [y/N] ")
    tty.flush()
    if tty.readline().strip().lower() != "y":
        sys.exit("not accepted, nothing downloaded")
dest = os.path.join(out, name)
with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Olympus"}), timeout=120) as r:
    data = r.read()
if len(data) != size:
    sys.exit(f"download is {len(data)} bytes, server said {size}; nothing written")
open(dest, "wb").write(data)
sd = os.path.join(out, "sdcard", "DCOLYMP")
os.makedirs(sd, exist_ok=True)
open(os.path.join(sd, f"{code}9999.BIN"), "wb").write(data)
print(f"wrote {dest}\nwrote {os.path.join(sd, code + '9999.BIN')}  (copy the DCOLYMP folder to the card's top level)")
print(f"sha256 {hashlib.sha256(data).hexdigest()}")
PY
