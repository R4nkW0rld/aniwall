Name:           universal-wallpaper-installer
Version:        1.0.0
Release:        1%{?dist}
Summary:        Cross-platform local wallpaper collection installer
License:        MIT
URL:            https://example.invalid/universal-wallpaper-installer
AutoReqProv:    no
Source0:        %{name}-launcher.sh
Source1:        %{name}.desktop
Source2:        icon.svg
Source3:        icon.png
Source4:        README.md
Source5:        LICENSE

%description
A graphical and command-line installer that copies a local wallpaper collection
into shared system wallpaper folders, registers it with supported desktop
environments, and safely removes only manifest-recorded app-owned files.

%prep
# Sources are staged by packaging/linux/build_rpm.sh.

%build
# PyInstaller bundle is built by packaging/linux/build_rpm.sh.

%install
rm -rf %{buildroot}
mkdir -p %{buildroot}/opt/universal-wallpaper-installer
cp -a %{_sourcedir}/app/. %{buildroot}/opt/universal-wallpaper-installer/
mkdir -p %{buildroot}%{_bindir}
install -m 0755 %{SOURCE0} %{buildroot}%{_bindir}/universal-wallpaper-installer
mkdir -p %{buildroot}%{_datadir}/applications
install -m 0644 %{SOURCE1} %{buildroot}%{_datadir}/applications/universal-wallpaper-installer.desktop
mkdir -p %{buildroot}%{_datadir}/icons/hicolor/scalable/apps
install -m 0644 %{SOURCE2} %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/universal-wallpaper-installer.svg
mkdir -p %{buildroot}%{_datadir}/icons/hicolor/512x512/apps
install -m 0644 %{SOURCE3} %{buildroot}%{_datadir}/icons/hicolor/512x512/apps/universal-wallpaper-installer.png
mkdir -p %{buildroot}%{_datadir}/doc/universal-wallpaper-installer
install -m 0644 %{SOURCE4} %{SOURCE5} %{buildroot}%{_datadir}/doc/universal-wallpaper-installer/

%files
/opt/universal-wallpaper-installer
%{_bindir}/universal-wallpaper-installer
%{_datadir}/applications/universal-wallpaper-installer.desktop
%{_datadir}/icons/hicolor/scalable/apps/universal-wallpaper-installer.svg
%{_datadir}/icons/hicolor/512x512/apps/universal-wallpaper-installer.png
%{_datadir}/doc/universal-wallpaper-installer

%changelog
* Sat Dec 19 2026 Universal Wallpaper Installer contributors - 1.0.0-1
- Initial release
