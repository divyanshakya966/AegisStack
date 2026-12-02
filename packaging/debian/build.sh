#!/usr/bin/env bash
#
# Build a Debian archive for AegisStack.
#
# The result is a .deb that installs the `aegis` command into /usr/bin, the
# same way the other security tools are installed on Kali Linux.
#
# Requirements (Debian/Ubuntu/Kali):
#   sudo apt install build-essential debhelper dh-python pybuild-plugin-pyproject \
#        python3-setuptools python3-all python3-pytest python3-pip fakeroot
#
# Usage:
#   ./packaging/debian/build.sh
#
# The resulting archives are written to ../dist/.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
DIST_DIR="${PROJECT_ROOT}/dist"
BUILD_ROOT="${PROJECT_ROOT}/.debian-build"

VERSION="$(grep -oP '^__version__\s*=\s*"\K[0-9.]+' "${PROJECT_ROOT}/src/aegisstack/__init__.py" | head -1)"
if [ -z "${VERSION}" ]; then
    echo "could not read the package version" >&2
    exit 1
fi

echo "==> Building aegisstack ${VERSION}"

rm -rf "${BUILD_ROOT}"
mkdir -p "${BUILD_ROOT}" "${DIST_DIR}"

# Stage the packaging metadata and the source tree.
mkdir -p "${BUILD_ROOT}/debian"
cp -R "${PROJECT_ROOT}/packaging/debian/." "${BUILD_ROOT}/debian/"
mkdir -p "${BUILD_ROOT}/packaging"
cp -R "${PROJECT_ROOT}/packaging/completions" "${BUILD_ROOT}/packaging/"
cp -R "${PROJECT_ROOT}/packaging/systemd" "${BUILD_ROOT}/packaging/"
cp "${PROJECT_ROOT}/pyproject.toml" "${BUILD_ROOT}/"
cp "${PROJECT_ROOT}/README.md" "${BUILD_ROOT}/"
cp "${PROJECT_ROOT}/LICENSE" "${BUILD_ROOT}/"
cp -R "${PROJECT_ROOT}/src" "${BUILD_ROOT}/"
cp -R "${PROJECT_ROOT}/tests" "${BUILD_ROOT}/"

cd "${BUILD_ROOT}"

if command -v dpkg-buildpackage > /dev/null 2>&1; then
    # The build sequence compiles the wheel and runs the test suite, the
    # binary sequence assembles the archives. The rules file is the entry
    # point, because it carries the build system selection.
    dpkg-buildpackage -b -us -uc
    find "${PROJECT_ROOT}" -maxdepth 2 -name '*.deb' \
        -not -path "${DIST_DIR}/*" -exec mv -f {} "${DIST_DIR}/" \;
    echo "==> Packages written to ${DIST_DIR}"
    ls -1 "${DIST_DIR}"/*.deb 2> /dev/null || true
else
    echo "==> 'dpkg-buildpackage' is not installed, falling back to a direct wheel build." >&2
    python3 -m pip install --upgrade build
    python3 -m build --wheel --outdir "${DIST_DIR}"
    echo "==> Wheel written to ${DIST_DIR}"
fi
