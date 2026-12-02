#!/usr/bin/env bash
#
# Build an RPM archive for AegisStack.
#
# The result is a .rpm that installs the `aegis` command into /usr/bin, the
# same way the other security tools are installed on Fedora and RHEL.
#
# Requirements (Fedora/RHEL):
#   sudo dnf install rpm-build python3-pip python3-setuptools python3-wheel \
#        python3-requests python3-rich python3-pytest systemd-rpm-macros
#
# Usage:
#   ./packaging/rpm/build.sh
#
# The resulting archives are written to ../dist/.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
DIST_DIR="${PROJECT_ROOT}/dist"
BUILD_ROOT="${PROJECT_ROOT}/.rpmbuild"

VERSION="$(grep -oP '^__version__\s*=\s*"\K[0-9.]+' "${PROJECT_ROOT}/src/aegisstack/__init__.py" | head -1)"
if [ -z "${VERSION}" ]; then
    echo "could not read the package version" >&2
    exit 1
fi

echo "==> Building aegisstack ${VERSION}"

if ! command -v rpmbuild > /dev/null 2>&1; then
    echo "==> 'rpmbuild' is not installed, falling back to a direct wheel build." >&2
    echo "    Install rpm-build to produce an RPM:" >&2
    echo "      sudo dnf install rpm-build" >&2
    python3 -m pip install --upgrade build
    python3 -m build --wheel --outdir "${DIST_DIR}"
    echo "==> Wheel written to ${DIST_DIR}"
    exit 0
fi

rm -rf "${BUILD_ROOT}"
mkdir -p "${BUILD_ROOT}"/{SOURCES,SPECS,BUILD,RPMS,SRPMS,BUILDROOT}
mkdir -p "${DIST_DIR}"

# rpmbuild expects a flat source tree, so the project is staged into a
# release directory that mirrors the upstream archive layout.
RELEASE_DIR="${BUILD_ROOT}/SOURCES/aegisstack-${VERSION}"
rm -rf "${RELEASE_DIR}"
mkdir -p "${RELEASE_DIR}"

for item in src packaging pyproject.toml README.md LICENSE; do
    cp -R "${PROJECT_ROOT}/${item}" "${RELEASE_DIR}/"
done

# The test suite is not part of the published archive, so the %check section
# is skipped when the sources are not present.
cp -R "${PROJECT_ROOT}/tests" "${RELEASE_DIR}/"

TARBALL="${BUILD_ROOT}/SOURCES/aegisstack-${VERSION}.tar.gz"
tar -czf "${TARBALL}" -C "${BUILD_ROOT}/SOURCES" "aegisstack-${VERSION}"

cp "${SCRIPT_DIR}/aegisstack.spec" "${BUILD_ROOT}/SPECS/"

# The sources are local, so the signature requirement is disabled for the
# build. The published packages are signed separately by the release
# workflow.
rpmbuild \
    --define "_topdir ${BUILD_ROOT}" \
    --define "_version ${VERSION}" \
    --define "dist %{nil}" \
    --define "_build_id_links none" \
    --define "version ${VERSION}" \
    --nodeps \
    --nosignature \
    -ba "${BUILD_ROOT}/SPECS/aegisstack.spec"

find "${BUILD_ROOT}/RPMS" -name '*.rpm' -exec cp {} "${DIST_DIR}/" \;
find "${BUILD_ROOT}/SRPMS" -name '*.rpm' -exec cp {} "${DIST_DIR}/" \;

echo "==> Packages written to ${DIST_DIR}"
ls -1 "${DIST_DIR}"/*.rpm 2> /dev/null || true
