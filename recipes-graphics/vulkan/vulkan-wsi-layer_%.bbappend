FILESEXTRAPATHS:prepend:jh7110 := "${THISDIR}/${PN}:"

# The PowerVR DDK lacks VK_KHR_calibrated_timestamps & imports fewer formats than it lists
SRC_URI:append:jh7110 = " \
    file://0003-Require-VK_KHR_calibrated_timestamps-only-for-present-timing.patch \
    file://0004-display-only-advertise-surface-formats-the-ICD-can-import.patch \
"

# The vendor 6.12 kernel predates the default_cma_region name
WSI_LAYER_HEAP:jh7110 = "linux,cma"

# The PowerVR DDK has no WSI; let the video group use the CMA heap
RRECOMMENDS:${PN}:append:jh7110 = " ${PN}-udev-rules"

PACKAGE_ARCH:jh7110 = "${MACHINE_ARCH}"
