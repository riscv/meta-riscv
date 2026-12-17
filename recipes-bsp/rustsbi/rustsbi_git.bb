SUMMARY = "RISC-V Supervisor Binary Interface implementation in Rust (RustSBI)"
DESCRIPTION = "RustSBI is an implementation of the RISC-V Supervisor Binary Interface (SBI) specification written in Rust, providing the Prototyper bare-metal M-mode firmware."
HOMEPAGE = "https://github.com/rustsbi/rustsbi"
# Covers RustSBI (MIT OR MulanPSL-2.0) and statically linked target crates/stdlib
# (fdt: MPL-2.0, spin: MIT, core/alloc: (Apache-2.0 OR MIT) AND Unicode-3.0,
# compiler_builtins: MIT AND Apache-2.0 WITH LLVM-exception).
LICENSE = "(MIT OR MulanPSL-2.0) AND MPL-2.0 AND (Apache-2.0 OR MIT) AND (Apache-2.0 WITH LLVM-exception) AND MIT AND Unicode-3.0"
LIC_FILES_CHKSUM = " \
    file://LICENSE-MULAN;md5=0fa7eac2a4e6e61b984f245547dfe796 \
    file://LICENSE-MIT;md5=a1b27de9c68579e76105aa954219182e \
"

inherit cargo_common cargo-update-recipe-crates deploy

PROVIDES += "virtual/sbi"

PACKAGE_ARCH = "${MACHINE_ARCH}"
B = "${WORKDIR}/build"

INHIBIT_DEFAULT_RUST_DEPS = "1"
DEPENDS += "rust-native cargo-native lld-native llvm-native"

SRCREV = "df2f3096209cb77696bd7aeb99be6f29dc1cfe95"
PV = "0.0.0+git"

SRC_URI = "git://github.com/rustsbi/rustsbi.git;protocol=https;branch=main"

require ${BPN}-crates.inc

RUSTSBI_CONFIG_FILE ??= ""
# Supported build modes: "dynamic" and "jump"
RUSTSBI_MODE ??= "dynamic"
RUSTSBI_TARGET ??= "${@'riscv32imac-unknown-none-elf' if d.getVar('TARGET_ARCH') == 'riscv32' else 'riscv64gc-unknown-none-elf'}"

# Point update_crates at an isolated copy of the root Cargo.lock so helper CLI
# lockfiles under .agents/ are not vendored without modifying ${S}.
CARGO_LOCK_SRC_DIR = "${WORKDIR}/cargo-lock"
do_update_crates[prefuncs] += "rustsbi_stage_root_lockfile"
rustsbi_stage_root_lockfile() {
    rm -rf "${CARGO_LOCK_SRC_DIR}"
    mkdir -p "${CARGO_LOCK_SRC_DIR}"
    cp "${S}/Cargo.lock" "${CARGO_LOCK_SRC_DIR}/Cargo.lock"
}

do_configure:append() {
    printf '\n[target.%s]\nlinker = "ld.lld"\n' "${RUSTSBI_TARGET}" >> "${CARGO_HOME}/config.toml"
}

do_compile() {
    export RUSTC_BOOTSTRAP=1
    export CARGO_NET_OFFLINE=true
    export CARGO_TARGET_DIR="${B}/target"
    export CARGO_WORKSPACE_DIR="${S}"
    # Avoid LLVM 23.1.7 riscv64 -O3 pass memory blowup in rustsbi-firmware-runtime
    export CARGO_PROFILE_RELEASE_OPT_LEVEL="2"

    # Expose Rust stdlib's vendored crates to cargo for -Z build-std=core,alloc
    for crate in "${STAGING_LIBDIR_NATIVE}/rustlib/src/rust/library/vendor/"*; do
        name="$(basename "$crate")"
        if [ ! -e "${CARGO_VENDORING_DIRECTORY}/${name}" ]; then
            ln -s "$crate" "${CARGO_VENDORING_DIRECTORY}/${name}"
        fi
    done

    # Remap TMPDIR paths even when xtask overrides CARGO_ENCODED_RUSTFLAGS
    mkdir -p "${WORKDIR}/bin"
    printf '%s\n' \
        '#!/bin/sh' \
        "exec \"\$@\" ${RUST_DEBUG_REMAP} --remap-path-prefix=\"${STAGING_LIBDIR_NATIVE}/rustlib/src/rust=/usr/src/rust\"" \
        > "${WORKDIR}/bin/rustc-remap"
    chmod +x "${WORKDIR}/bin/rustc-remap"
    export RUSTC_WRAPPER="${WORKDIR}/bin/rustc-remap"

    CONFIG_ARG=""
    if [ -n "${RUSTSBI_CONFIG_FILE}" ]; then
        CONFIG_ARG="--config-file ${RUSTSBI_CONFIG_FILE}"
    fi

    cd "${S}"
    cargo run --offline --frozen --package xtask --release -- \
        prototyper build --target "${RUSTSBI_TARGET}" ${CONFIG_ARG} ${RUSTSBI_MODE}
}

do_install() {
    install -d "${D}/share/rustsbi"
    OUT_DIR="${B}/target/${RUSTSBI_TARGET}/release"
    install -m 0644 "${OUT_DIR}/rustsbi-prototyper-${RUSTSBI_MODE}.bin" "${D}/share/rustsbi/rustsbi-fw_${RUSTSBI_MODE}.bin"
    install -m 0755 "${OUT_DIR}/rustsbi-prototyper-${RUSTSBI_MODE}.elf" "${D}/share/rustsbi/rustsbi-fw_${RUSTSBI_MODE}.elf"
}

do_deploy() {
    install -m 0644 "${D}/share/rustsbi/rustsbi-fw_${RUSTSBI_MODE}.bin" "${DEPLOYDIR}/rustsbi-fw_${RUSTSBI_MODE}.bin"
    install -m 0755 "${D}/share/rustsbi/rustsbi-fw_${RUSTSBI_MODE}.elf" "${DEPLOYDIR}/rustsbi-fw_${RUSTSBI_MODE}.elf"
}

addtask deploy before do_build after do_install

FILES:${PN} += "/share/rustsbi/rustsbi-fw_${RUSTSBI_MODE}.*"

# Bare-metal M-mode firmware ELFs intentionally do not carry GNU_HASH.
INSANE_SKIP:${PN} += "ldflags"

COMPATIBLE_HOST = "(riscv64|riscv32).*"
