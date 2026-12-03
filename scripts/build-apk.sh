#!/usr/bin/env bash
set -euo pipefail

fail() {
    printf 'build-apk: %s\n' "$*" >&2
    exit 1
}

if [[ $# -ne 2 || $1 != --output || $2 != /*.apk ]]; then
    fail 'usage: bash scripts/build-apk.sh --output /absolute/path.apk'
fi
output=$2
[[ -d ${output%/*}/ && ! -d $output ]] || fail 'output must name an APK in an existing directory'

repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
sdk=${ANDROID_HOME:-${ANDROID_SDK_ROOT:-"$repo/sdk"}}
platform="$sdk/platforms/android-35/android.jar"
build_tools="$sdk/build-tools/35.0.0"
[[ -r $platform ]] || fail 'Android SDK Platform 35 is required'
for tool in aapt2 d8 zipalign; do
    [[ -x $build_tools/$tool ]] || fail 'Android SDK Build Tools 35.0.0 are required'
done

if [[ -n ${JAVA_HOME:-} ]]; then
    export PATH="$JAVA_HOME/bin:$PATH"
    [[ -x $JAVA_HOME/bin/javac && -x $JAVA_HOME/bin/java ]] || fail 'JAVA_HOME must point to a JDK 17 installation'
fi
javac_version=$(javac -version 2>&1) || fail 'JDK 17 is required'
[[ $javac_version =~ ^javac\ 17([.]|$) ]] || fail 'JDK 17 is required'
command -v python3 >/dev/null || fail 'Python 3 is required'

export LC_ALL=C.UTF-8 TZ=UTC
work=$(mktemp -d -- "${output%/*}/.build-apk.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
mkdir -- "$work/classes" "$work/dex"

shopt -s globstar nullglob
sources=("$repo"/app/src/**/*.java)
(( ${#sources[@]} )) || fail 'no Java sources found in app/src'
javac --release 8 -encoding UTF-8 -classpath "$platform" -d "$work/classes" "${sources[@]}"
classes=("$work"/classes/**/*.class)
"$build_tools/d8" --release --min-api 26 --lib "$platform" --output "$work/dex" "${classes[@]}"
"$build_tools/aapt2" link -I "$platform" --manifest "$repo/app/AndroidManifest.xml" -o "$work/manifest.apk"

python3 - "$work" "${SOURCE_DATE_EPOCH-315532800}" <<'PY'
import datetime
import pathlib
import re
import sys
import zipfile

work = pathlib.Path(sys.argv[1])
epoch = sys.argv[2]
if not re.fullmatch(r"[0-9]+", epoch):
    sys.exit("build-apk: SOURCE_DATE_EPOCH must be a nonnegative integer")
epoch = int(epoch.lstrip("0")[:11] or "0")

# ZIP timestamps are UTC here, with a 1980–2107 range and two-second resolution.
epoch = min(max(epoch, 315532800), 4354819198)
stamp = datetime.datetime.fromtimestamp(epoch, datetime.timezone.utc).timetuple()[:6]

with zipfile.ZipFile(work / "manifest.apk") as linked, zipfile.ZipFile(work / "unaligned.apk", "w") as apk:
    def add(name, data):
        entry = zipfile.ZipInfo(name, stamp)
        entry.create_system = 3
        entry.external_attr = 0o100644 << 16
        apk.writestr(entry, data)

    for name in sorted(linked.namelist()):
        add(name, linked.read(name))
    for dex in sorted((work / "dex").glob("classes*.dex")):
        add(dex.name, dex.read_bytes())
PY

"$build_tools/zipalign" 4 "$work/unaligned.apk" "$work/audit.apk"
mv -fT -- "$work/audit.apk" "$output"
