%global forgeurl https://github.com/divyanshakya966/AegisStack

%global pypi_name aegisstack

Name:           aegisstack
Version:        %{?version}%{!?version:1.2.0}
Release:        1%{?dist}
Summary:        Local-first security and engineering toolkit

License:        MIT
URL:            %{forgeurl}
Source0:        %{forgeurl}/archive/%{version}/%{name}-%{version}.tar.gz
BuildArch:      noarch

Requires:       python3 >= 3.10
Requires:       python3-requests
Requires:       python3-rich
%{?systemd_requires}
Recommends:     python3-fastapi
Recommends:     python3-uvicorn
Recommends:     python3-multipart
Recommends:     python3-bandit
Recommends:     python3-pip-audit

BuildRequires:  python3-setuptools
BuildRequires:  python3-wheel
# The test suite imports the runtime dependencies, so they must be present
# for the %check section.
BuildRequires:  python3-requests
BuildRequires:  python3-rich

# The package is architecture independent, so the version specific bytecode
# that the byte-compile scriptlet would generate must not be shipped. Python
# compiles the modules on first import instead.
%global __brp_byte_compile %{nil}
%global __brp_python_bytecompile %{nil}

%if 0%{?fedora}
BuildRequires:  python3-pytest
%endif

%description
AegisStack is a local-first assistant for security analysis and software
development. It analyses logs, parses scan output, explains vulnerabilities,
reviews source code, audits dependencies and runs static analysis without
sending data to a third party.

The package installs the "aegis" command. The web dashboard needs the
optional "aegisstack-web" subpackage.

%package web
Summary:        AegisStack web dashboard runtime
Requires:       %{name} = %{version}-%{release}
Requires:       python3-fastapi
Requires:       python3-uvicorn
Requires:       python3-multipart

%description web
The FastAPI and uvicorn runtime required by the AegisStack local web
dashboard. Install this package to run "aegis --serve".

%package -n python3-aegisstack
Summary:        %{summary}
%{?python_provide:%python_provide python3-aegisstack}
BuildArch:      noarch

%description -n python3-aegisstack
The AegisStack Python package. Most users should install the %{name} package
instead, which provides the "aegis" command.

%prep
%autosetup -n %{name}-%{version}

%build
# The project ships a PEP 517 build. The wheel is produced with the standard
# frontend rather than by calling setup.py directly. Building without
# isolation keeps the build offline and reproducible.
%{__python3} -m pip wheel --no-deps --no-build-isolation \
    --wheel-dir %{_builddir}/wheels .

%install
rm -rf %{buildroot}
mkdir -p %{buildroot}

%{__python3} -m pip install --no-deps --no-compile --no-index \
    --root %{buildroot} \
    --prefix /usr \
    %{_builddir}/wheels/*.whl

# The shell completions, the systemd unit and the environment file are the
# same assets the Debian package installs.
install -d %{buildroot}%{_datadir}/bash-completion/completions
install -m 0644 packaging/completions/aegis.bash \
    %{buildroot}%{_datadir}/bash-completion/completions/aegis

install -d %{buildroot}%{_datadir}/zsh/site-functions
install -m 0644 packaging/completions/_aegis \
    %{buildroot}%{_datadir}/zsh/site-functions/_aegis

install -d %{buildroot}%{_unitdir}
install -m 0644 packaging/systemd/aegisstack.service \
    %{buildroot}%{_unitdir}/aegisstack.service

install -d %{buildroot}%{_sysconfdir}/sysconfig
install -m 0644 packaging/systemd/aegisstack.default \
    %{buildroot}%{_sysconfdir}/sysconfig/aegisstack

install -d %{buildroot}%{_localstatedir}/lib/aegis
install -d %{buildroot}%{_localstatedir}/lib/aegis/reports
install -d %{buildroot}%{_localstatedir}/log/aegis

install -d %{buildroot}%{_prefix}/lib/tmpfiles.d
install -m 0644 packaging/systemd/aegisstack.tmpfiles \
    %{buildroot}%{_prefix}/lib/tmpfiles.d/aegisstack.conf

# The wheel build byte-compiles the modules, but RPM packages ship the
# bytecode through its own build step, so the cached files are removed.
find %{buildroot} -type d -name '__pycache__' -prune -exec rm -rf {} +
find %{buildroot} -type f -name 'direct_url.json' -delete
find %{buildroot} -type f -name 'REQUESTED' -delete

%check
# The suite is hermetic: no live Ollama endpoint and no network access. It
# runs when pytest is available, which is the case on Fedora.
if %{__python3} -c "import pytest" > /dev/null 2>&1; then
    PYTHONPATH=%{_builddir}/%{name}-%{version}/src \
        %{__python3} -m pytest tests/ -q
fi

%pre
getent group aegis > /dev/null || groupadd -r aegis
getent passwd aegis > /dev/null || \
    useradd -r -g aegis -d %{_localstatedir}/lib/aegis \
        -s /sbin/nologin -c "AegisStack service account" aegis
exit 0

%post
%systemd_post aegisstack.service

%preun
%systemd_preun aegisstack.service

%postun
%systemd_postun_with_restart aegisstack.service

%files
%license LICENSE
%doc README.md
%{_bindir}/aegis
%{_datadir}/bash-completion/completions/aegis
%{_datadir}/zsh/site-functions/_aegis
%{_unitdir}/aegisstack.service
%config(noreplace) %{_sysconfdir}/sysconfig/aegisstack
%{_prefix}/lib/tmpfiles.d/aegisstack.conf
%attr(750,aegis,aegis) %dir %{_localstatedir}/lib/aegis
%attr(750,aegis,aegis) %dir %{_localstatedir}/lib/aegis/reports
%attr(750,aegis,aegis) %dir %{_localstatedir}/log/aegis

%files web
%{_prefix}/lib/python*/site-packages/aegisstack/web/

%files -n python3-aegisstack
%{_prefix}/lib/python*/site-packages/aegisstack/
%exclude %{_prefix}/lib/python*/site-packages/aegisstack/web
%{_prefix}/lib/python*/site-packages/aegisstack-*.dist-info/

%changelog
* Wed Dec 02 2026 AegisStack maintainers <noreply@example.invalid> - 1.2.0-1
- Package the tool for Fedora and RHEL so that "dnf install aegisstack"
  provides the "aegis" command.
- Split the dashboard runtime into the aegisstack-web subpackage.
- Ship the bash and zsh completion scripts, the systemd unit and the
  environment file.
