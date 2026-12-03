TERMUX_PKG_HOMEPAGE=https://mpv.io/
TERMUX_PKG_DESCRIPTION="Command-line media player (kitty VO with t=s path-backed frames)"
TERMUX_PKG_LICENSE="GPL-2.0-or-later"
TERMUX_PKG_MAINTAINER="Joshua Kahn <tom@termux.dev>"
# Keep in sync with mpv-x at termux-pacman/termux-packages ca52db5.
TERMUX_PKG_VERSION="0.42.0"
TERMUX_PKG_REVISION="1"
# Prepared by .github/workflows/mpv-kitty.yml: upstream v0.42.0 + our patch.
# The path is visible inside the package-builder container at this location.
TERMUX_PKG_SRCURL="file:///home/builder/termux-packages/local-src/mpv"
TERMUX_PKG_DEPENDS="alsa-lib, ffmpeg, jack, libandroid-glob, libandroid-support, libarchive, libass, libcaca, libcurl, libiconv, libplacebo, libsixel, libuchardet, luajit, openal-soft, pulseaudio, rubberband, zlib"
TERMUX_PKG_PROVIDES="mpv=0.42.0"
TERMUX_PKG_CONFLICTS="mpv"
TERMUX_PKG_REPLACES="mpv"
TERMUX_PKG_AUTO_UPDATE=false
TERMUX_PKG_RM_AFTER_INSTALL="share/icons share/applications"
TERMUX_PKG_EXTRA_CONFIGURE_ARGS="
-Dlibmpv=true
-Dlua=luajit
-Ddvdnav=disabled
-Dlcms2=disabled
-Dlibbluray=disabled
-Dvapoursynth=disabled
-Dzimg=disabled
-Dopenal=enabled
-Ddrm=disabled
-Dgbm=disabled
-Dgl=disabled
-Djpeg=disabled
-Dvdpau=disabled
-Dvaapi=disabled
-Dvulkan=disabled
-Dwayland=disabled
-Dx11=disabled
-Dx11-clipboard=disabled
-Dxv=disabled
-Dandroid-media-ndk=disabled
-Daaudio=enabled
"

# shellcheck disable=SC2031
termux_step_post_get_source() {
	# Version guard copied from the stock mpv recipe.
	local ver_m ver_x
	ver_m="${TERMUX_PKG_VERSION#*:}"
	ver_x="$(
		. "$TERMUX_SCRIPTDIR/x11-packages/mpv-x/build.sh"
		echo "${TERMUX_PKG_VERSION#*:}"
	)"
	if [[ "${ver_m}" != "${ver_x}" ]]; then
		termux_error_exit "Version mismatch between mpv and mpv-x."
	fi
}

# shellcheck disable=SC2031
termux_step_pre_configure() {
	# Adapted from the stock mpv recipe (pulseaudio/aaudio workaround).
	if (( TERMUX_PKG_API_LEVEL < 26 )); then
		local _libdir="$TERMUX_PKG_TMPDIR/libaaudio"
		rm -rf "${_libdir}"
		mkdir -p "${_libdir}"
		cp "$TERMUX_STANDALONE_TOOLCHAIN/sysroot/usr/lib/$TERMUX_HOST_PLATFORM/26/libaaudio.so" \
			"${_libdir}"
		LDFLAGS+=" -L${_libdir}"
		sed -i "s/aaudio_opt = get_option('aaudio').require(features\['android'\])/aaudio_opt = get_option('aaudio')/" "${TERMUX_PKG_SRCDIR}/meson.build"
	fi
	LDFLAGS+=" -landroid-glob"
	sed -i "s/host_machine.system() == 'android'/false/" "${TERMUX_PKG_SRCDIR}/meson.build"
}

termux_step_post_make_install() {
	# No $PREFIX/etc/mpv/mpv.conf here: the stock file sets vid=no.
	install -Dm600 -t "$TERMUX_PREFIX/share/mpv/scripts/" "$TERMUX_PKG_SRCDIR/TOOLS/lua"/*
}
