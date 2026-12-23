# vim: et:ts=3:sw=3:sts=3
%global _enable_debug_package 0
%global debug_package %{nil}
%global __os_install_post %{nil}

%define uid   audiobookshelf
%define gid   audiobookshelf

%define node  24.24.0
# React web client release, pinned by clientReactRelease in package.json
%define client  1.1.0


Name:          audiobookshelf
Version:       3.0.1
Release:       1%{?dist}
Summary:       A self-hosted audiobook and podcast server.

Group:         Applications/Multimedia
License:       GPL-3.0
URL:           https://audiobookshelf.org
Source0:       https://github.com/advplyr/audiobookshelf/archive/refs/tags/v%{version}.tar.gz
Source1:       https://nodejs.org/download/release/v%{node}/node-v%{node}-linux-x64.tar.gz
Source2:       https://github.com/audiobookshelf/audiobookshelf-client-react/releases/download/v%{client}/audiobookshelf-client-runtime.tar.gz#/audiobookshelf-client-runtime-%{client}.tar.gz

BuildRequires: tar
BuildRequires: gzip
BuildRequires: nodejs

# No dependency on ffmpeg: Audiobookshelf accepts ffmpeg 5.1 only and
# downloads it on its own if no matching version is found.
# we need node 24
#Requires: nodejs >= 1:20

BuildRequires:     systemd
Requires(post):    systemd
Requires(preun):   systemd
Requires(postun):  systemd


%description
Audiobookshelf is a self-hosted audiobook and podcast server.


%prep
%setup -q
tar xf %{SOURCE1}
mkdir client-react
tar xf %{SOURCE2} -C client-react --strip-components=1


%build
# Set npm path
npmpath="$(readlink -f node-v%{node}-linux-x64/bin)"
export PATH=${npmpath}:${PATH}

# Build server
# First install includes dev dependencies for the TypeScript compiler,
# second install produces the production dependency tree.
npm ci --ignore-scripts
npm run build:server
rm -rf node_modules
npm ci --omit=dev

# Update systemd unit
sed -i 's#^WorkingDirectory=.*$#WorkingDirectory=%{_sharedstatedir}/%{name}#' build/debian/lib/systemd/system/audiobookshelf.service
sed -i 's#^ExecStart=.*$#ExecStart=%{_bindir}/%{name} --source=rpm#' build/debian/lib/systemd/system/audiobookshelf.service
sed -i 's#^Environment=REACT_CLIENT_PATH=.*$#Environment=REACT_CLIENT_PATH=%{_sharedstatedir}/%{name}/client-react#' build/debian/lib/systemd/system/audiobookshelf.service
grep -qx 'Environment=REACT_CLIENT_PATH=%{_sharedstatedir}/%{name}/client-react' build/debian/lib/systemd/system/audiobookshelf.service

# Build configuration
echo METADATA_PATH=%{_sharedstatedir}/%{name}/metadata  > etc-default-audiobookshelf
echo CONFIG_PATH=%{_sharedstatedir}/%{name}/config     >> etc-default-audiobookshelf
echo PORT=13378                                        >> etc-default-audiobookshelf
echo HOST=127.0.0.1                                    >> etc-default-audiobookshelf

echo '#!/bin/sh'                > bin-%{name}
echo 'cd %{_datadir}/%{name}/' >> bin-%{name}
echo 'export PATH=.:$PATH'     >> bin-%{name}
echo 'export REACT_CLIENT_PATH="${REACT_CLIENT_PATH:-%{_sharedstatedir}/%{name}/client-react}"' >> bin-%{name}
echo 'node dist-server/index.js $@' >> bin-%{name}


%install
rm -rf %{buildroot}

# Create directories
mkdir -m 755 -p %{buildroot}%{_sharedstatedir}/%{name}/metadata
mkdir -m 755 -p %{buildroot}%{_sharedstatedir}/%{name}/config
mkdir -m 755 -p %{buildroot}%{_datadir}/%{name}

# Add node
install -m 0755 node-v*/bin/node %{buildroot}%{_datadir}/%{name}/node

# Add Audiobookshelf
# The pristine web client. It is copied to a writable location on install.
mv client-react/ %{buildroot}%{_datadir}/%{name}/
rm -rf dist-server/test dist-server/.tsbuildinfo
mv node_modules/ package.json package-lock.json index.js server/ dist-server/ %{buildroot}%{_datadir}/%{name}/

# Install systemd unit file
install -p -D -m 0644 \
   build/debian/lib/systemd/system/audiobookshelf.service \
   %{buildroot}%{_unitdir}/%{name}.service

# Install configuration
install -p -D -m 0644 etc-default-audiobookshelf %{buildroot}%{_sysconfdir}/default/%{name}

# Install binary
install -p -D -m 0755 bin-%{name} %{buildroot}%{_bindir}/%{name}


%pre
# Create user and group if nonexistent
if [ ! $(getent group %{gid}) ]; then
   groupadd -r %{gid} > /dev/null 2>&1 || :
fi
if [ ! $(getent passwd %{uid}) ]; then
   useradd -M -r -d /srv/opencast -g %{gid} %{uid} > /dev/null 2>&1 || :
fi


%post
%systemd_post audiobookshelf.service

# On startup, the server rewrites a base path placeholder in the web client
# and Next.js writes its cache there. Hence, the server runs a writable copy of
# the client. Replacing it on every install also drops the rewrite state of the
# previous installation.
rm -rf %{_sharedstatedir}/%{name}/client-react
cp -R %{_datadir}/%{name}/client-react %{_sharedstatedir}/%{name}/client-react
chown -R %{uid}:%{gid} %{_sharedstatedir}/%{name}/client-react

# (SELinux) Remove the rule for the old Vue client served by httpd
semanage fcontext -d -t httpd_sys_content_t "%{_datadir}/%{name}/client/dist(/.*)?" > /dev/null 2>&1 || :


%preun
%systemd_preun audiobookshelf.service


%postun
%systemd_postun_with_restart audiobookshelf.service

# Remove the writable copy of the web client on uninstall
if [ $1 -eq 0 ]; then
   rm -rf %{_sharedstatedir}/%{name}/client-react
fi


%files
%config(noreplace) %{_sysconfdir}/default/%{name}
%{_unitdir}/%{name}.service
%{_bindir}/%{name}
%{_datadir}/%{name}
%attr(755,%{uid},%{gid}) %{_sharedstatedir}/%{name}


%changelog
* Wed Dec 23 2026 Lars Kiesow <lkiesow@uos.de> - 3.0.1-1
- Update to 3.0.1

* Sun Dec 20 2026 Lars Kiesow <lkiesow@uos.de> - 3.0.0-1
- Update to 3.0.0
- Ship the prebuilt React web client and run a writable copy of it from
  /var/lib/audiobookshelf/client-react
- Drop dependencies on ffmpeg and tone, which Audiobookshelf no longer uses
- Remove the SELinux rule for the old Vue web client

* Sun Dec 13 2026 Lars Kiesow <lkiesow@uos.de> - 2.39.0-1
- Update to 2.39.0

* Wed Dec 09 2026 Lars Kiesow <lkiesow@uos.de> - 2.38.0-3
- Update Node.js to 24.24.0

* Tue Dec 01 2026 Lars Kiesow <lkiesow@uos.de> - 2.38.0-2
- Update Node.js to 24.23.0

* Wed Nov 18 2026 Lars Kiesow <lkiesow@uos.de> - 2.38.0-1
- Update to 2.38.0

* Thu Nov 12 2026 Lars Kiesow <lkiesow@uos.de> - 2.37.2-3
- Update Node.js to 24.22.3

* Thu Oct 29 2026 Lars Kiesow <lkiesow@uos.de> - 2.37.2-2
- Update Node.js to 24.22.2

* Sat Oct 24 2026 Lars Kiesow <lkiesow@uos.de> - 2.37.2-1
- Update to 2.37.2

* Thu Oct 22 2026 Lars Kiesow <lkiesow@uos.de> - 2.37.1-4
- Build and run the compiled server entry point (dist-server/index.js)
  like upstream's Docker and Debian packages instead of prod.js

* Thu Oct 22 2026 Lars Kiesow <lkiesow@uos.de> - 2.37.1-3
- Update bundled Node.js to 24.22.1 (October 2026 security release)
- Replace deprecated npm flags

* Wed Sep 30 2026 Lars Kiesow <lkiesow@uos.de> - 2.37.1-1
- Update to 2.37.1

* Tue Sep 29 2026 Lars Kiesow <lkiesow@uos.de> - 2.37.0-1
- Update to 2.37.0

* Thu Sep 17 2026 Lars Kiesow <lkiesow@uos.de> - 2.36.1-1
- Update to 2.36.1

* Tue Jul 28 2026 Lars Kiesow <lkiesow@uos.de> - 2.36.0-1
- Update to 2.36.0

* Fri May 29 2026 Lars Kiesow <lkiesow@uos.de> - 2.35.1-1
- Update to 2.35.1

* Mon May 18 2026 Lars Kiesow <lkiesow@uos.de> - 2.35.0-1
- Update to 2.35.0

* Tue Apr 28 2026 Lars Kiesow <lkiesow@uos.de> - 2.34.0-1
- Update to 2.34.0

* Mon Apr 20 2026 Lars Kiesow <lkiesow@uos.de> - 2.33.2-1
- Update to 2.33.2

* Fri Mar 20 2026 Lars Kiesow <lkiesow@uos.de> - 2.33.1-1
- Update to 2.33.1

* Fri Mar 13 2026 Lars Kiesow <lkiesow@uos.de> - 2.33.0-1
- Update to 2.33.0

* Wed Dec 24 2025 Lars Kiesow <lkiesow@uos.de> - 2.32.1-1
- Update to 2.32.1

* Mon Dec 22 2025 Lars Kiesow <lkiesow@uos.de> - 2.32.0-1
- Update to 2.32.0

* Tue Dec 02 2025 Lars Kiesow <lkiesow@uos.de> - 2.31.0-1
- Update to 2.31.0

* Thu Oct 09 2025 Lars Kiesow <lkiesow@uos.de> - 2.30.0-1
- Update to 2.30.0

* Tue Aug 26 2025 Lars Kiesow <lkiesow@uos.de> - 2.29.0-1
- Update to 2.29.0

* Mon Aug 11 2025 Lars Kiesow <lkiesow@uos.de> - 2.28.0-1
- Update to 2.28.0

* Sun Aug 03 2025 Lars Kiesow <lkiesow@uos.de> - 2.27.0-1
- Update to 2.27.0

* Thu Jul 24 2025 Lars Kiesow <lkiesow@uos.de> - 2.26.3-1
- Update to 2.26.3

* Tue Jul 22 2025 Lars Kiesow <lkiesow@uos.de> - 2.26.2-1
- Update to 2.26.2

* Thu Jul 17 2025 Lars Kiesow <lkiesow@uos.de> - 2.26.1-1
- Update to 2.26.1

* Sun Jul 13 2025 Lars Kiesow <lkiesow@uos.de> - 2.26.0-1
- Update to 2.26.0

* Sun Jun 15 2025 Lars Kiesow <lkiesow@uos.de> - 2.25.1-1
- Update to 2.25.1

* Mon Jun 02 2025 Lars Kiesow <lkiesow@uos.de> - 2.24.0-1
- Update to 2.24.0

* Sat May 17 2025 Lars Kiesow <lkiesow@uos.de> - 2.23.0-1
- Update to 2.23.0

* Thu May 15 2025 Lars Kiesow <lkiesow@uos.de> - 2.22.0-1
- Update to 2.22.0

* Mon Apr 28 2025 Lars Kiesow <lkiesow@uos.de> - 2.21.0-1
- Update to 2.21.0

* Tue Mar 18 2025 Lars Kiesow <lkiesow@uos.de> - 2.20.0-1
- Update to 2.20.0

* Mon Feb 24 2025 Lars Kiesow <lkiesow@uos.de> - 2.19.5-1
- Update to 2.19.5

* Thu Feb 20 2025 Lars Kiesow <lkiesow@uos.de> - 2.19.4-1
- Update to 2.19.4

* Mon Feb 17 2025 Lars Kiesow <lkiesow@uos.de> - 2.19.3-1
- Update to 2.19.3

* Thu Feb 13 2025 Lars Kiesow <lkiesow@uos.de> - 2.19.2-1
- Update to 2.19.2

* Wed Feb 12 2025 Lars Kiesow <lkiesow@uos.de> - 2.19.1-1
- Update to 2.19.1

* Mon Feb 03 2025 Lars Kiesow <lkiesow@uos.de> - 2.19.0-1
- Update to 2.19.0

* Tue Jan 21 2025 Lars Kiesow <lkiesow@uos.de> - 2.18.1-1
- Update to 2.18.1

* Mon Jan 20 2025 Lars Kiesow <lkiesow@uos.de> - 2.18.0-1
- Update to 2.18.0

* Thu Jan 02 2025 Lars Kiesow <lkiesow@uos.de> - 2.17.7-1
- Update to 2.17.7

* Mon Dec 30 2024 Lars Kiesow <lkiesow@uos.de> - 2.17.6-1
- Update to 2.17.6

* Mon Dec 09 2024 Lars Kiesow <lkiesow@uos.de> - 2.17.5-1
- Update to 2.17.5

* Fri Dec 06 2024 Lars Kiesow <lkiesow@uos.de> - 2.17.4-1
- Update to 2.17.4

* Sun Dec 01 2024 Lars Kiesow <lkiesow@uos.de> - 2.17.3-1
- Update to 2.17.3

* Fri Nov 22 2024 Lars Kiesow <lkiesow@uos.de> - 2.17.2-1
- Update to 2.17.2

* Mon Nov 18 2024 Lars Kiesow <lkiesow@uos.de> - 2.17.1-1
- Update to 2.17.1

* Mon Nov 18 2024 Lars Kiesow <lkiesow@uos.de> - 2.17.0-1
- Update to 2.17.0

* Wed Oct 30 2024 Lars Kiesow <lkiesow@uos.de> - 2.16.2-1
- Update to 2.16.2

* Tue Oct 29 2024 Lars Kiesow <lkiesow@uos.de> - 2.16.1-1
- Update to 2.16.1

* Mon Oct 28 2024 Lars Kiesow <lkiesow@uos.de> - 2.16.0-1
- Update to 2.16.0

* Sat Oct 19 2024 Lars Kiesow <lkiesow@uos.de> - 2.15.1-1
- Update to 2.15.1

* Sun Oct 13 2024 Lars Kiesow <lkiesow@uos.de> - 2.15.0-1
- Update to 2.15.0

* Sun Oct 06 2024 Lars Kiesow <lkiesow@uos.de> - 2.14.0-1
- Update to 2.14.0

* Tue Sep 10 2024 Lars Kiesow <lkiesow@uos.de> - 2.13.4-1
- Update to 2.13.4

* Tue Sep 03 2024 Lars Kiesow <lkiesow@uos.de> - 2.13.3-1
- Update to 2.13.3

* Mon Sep 02 2024 Lars Kiesow <lkiesow@uos.de> - 2.13.2-1
- Update to 2.13.2

* Sun Sep 01 2024 Lars Kiesow <lkiesow@uos.de> - 2.13.0-1
- Update to 2.13.0

* Sat Aug 10 2024 Lars Kiesow <lkiesow@uos.de> - 2.12.3-1
- Update to 2.12.3

* Fri Aug 09 2024 Lars Kiesow <lkiesow@uos.de> - 2.12.2-1
- Update to 2.12.2

* Tue Aug 06 2024 Lars Kiesow <lkiesow@uos.de> - 2.12.1-1
- Update to 2.12.1

* Mon Aug 05 2024 Lars Kiesow <lkiesow@uos.de> - 2.12.0-1
- Update to 2.12.0

* Mon Jul 08 2024 Lars Kiesow <lkiesow@uos.de> - 2.11.0-1
- Update to 2.11.0

* Tue May 28 2024 Lars Kiesow <lkiesow@uos.de> - 2.10.1-1
- Update to 2.10.1

* Mon May 27 2024 Lars Kiesow <lkiesow@uos.de> - 2.10.0-1
- Update to 2.10.0

* Mon Apr 22 2024 Lars Kiesow <lkiesow@uos.de> - 2.9.0-1
- Update to 2.9.0

* Sun Mar 17 2024 Lars Kiesow <lkiesow@uos.de> - 2.8.1-1
- Update to 2.8.1

* Tue Feb 27 2024 Lars Kiesow <lkiesow@uos.de> - 2.8.0-2
- Use Node.js 20.x

* Tue Feb 20 2024 Lars Kiesow <lkiesow@uos.de> - 2.8.0-1
- Update to 2.8.0

* Wed Jan 17 2024 Lars Kiesow <lkiesow@uos.de> - 2.7.2-1
- Update to 2.7.2

* Mon Jan 01 2024 Lars Kiesow <lkiesow@uos.de> - 2.7.1-1
- Update to 2.7.1

* Sun Dec 24 2023 Lars Kiesow <lkiesow@uos.de> - 2.7.0-1
- Update to 2.7.0

* Tue Nov 28 2023 Lars Kiesow <lkiesow@uos.de> - 2.6.0-1
- Update to 2.6.0

* Mon Oct 30 2023 Lars Kiesow <lkiesow@uos.de> - 2.5.0-1
- Update to 2.5.0

* Sun Oct 01 2023 Lars Kiesow <lkiesow@uos.de> - 2.4.4-1
- Update to 2.4.4

* Mon Sep 18 2023 Lars Kiesow <lkiesow@uos.de> - 2.4.3-1
- Update to 2.4.3

* Thu Sep 14 2023 Lars Kiesow <lkiesow@uos.de> - 2.4.2-1
- Update to 2.4.2

* Sun Sep 10 2023 Lars Kiesow <lkiesow@uos.de> - 2.4.1-1
- Update to 2.4.1

* Sat Sep 09 2023 Lars Kiesow <lkiesow@uos.de> - 2.4.0-1
- Update to 2.4.0

* Thu Jul 20 2023 Lars Kiesow <lkiesow@uos.de> - 2.3.3-1
- Update to 2.3.3

* Tue Jul 18 2023 Lars Kiesow <lkiesow@uos.de> - 2.3.2-1
- Update to 2.3.2

* Sun Jul 16 2023 Lars Kiesow <lkiesow@uos.de> - 2.3.1-1
- Update to 2.3.1

* Sun Jul 16 2023 Lars Kiesow <lkiesow@uos.de> - 2.3.0-1
- Update to 2.3.0

* Sun Jun 11 2023 Lars Kiesow <lkiesow@uos.de> - 2.2.23-1
- Update to 2.2.23

* Wed May 31 2023 Lars Kiesow <lkiesow@uos.de> - 2.2.22-1
- Update to 2.2.22

* Sun May 28 2023 Lars Kiesow <lkiesow@uos.de> - 2.2.21-1
- Update to 2.2.21

* Sat May 06 2023 Lars Kiesow <lkiesow@uos.de> - 2.2.20-1
- Update to 2.2.20

* Mon Apr 17 2023 Lars Kiesow <lkiesow@uos.de> - 2.2.19-1
- Update to 2.2.19

* Mon Apr 03 2023 Lars Kiesow <lkiesow@uos.de> - 2.2.18-1
- Update to 2.2.18

* Wed Mar 29 2023 Lars Kiesow <lkiesow@uos.de> - 2.2.17-1
- Update to 2.2.17

* Tue Mar 28 2023 Lars Kiesow <lkiesow@uos.de> - 2.2.16-1
- Update to 2.2.16

* Sun Mar 19 2023 Lars Kiesow <lkiesow@uos.de> - 2.2.17-1
- Update to 2.2.17

* Mon Mar 06 2023 Lars Kiesow <lkiesow@uos.de> - 2.2.16-1
- Update to 2.2.16

* Sun Feb 12 2023 Lars Kiesow <lkiesow@uos.de> - 2.2.15-1
- Update to 2.2.15

* Thu Feb 02 2023 Lars Kiesow <lkiesow@uos.de> - 2.2.14-2
- Package built without pkg
- Include node binary on el8 only
- Allow httpd to deliver client )SELinux label=

* Thu Feb 02 2023 Lars Kiesow <lkiesow@uos.de> - 2.2.14-1
- Update to 2.2.14

* Wed Feb 01 2023 Lars Kiesow <lkiesow@uos.de> - 2.2.13-1
- Update to 2.2.13

* Fri Jan 20 2023 Lars Kiesow <lkiesow@uos.de> - 2.2.12-1
- Initial build

