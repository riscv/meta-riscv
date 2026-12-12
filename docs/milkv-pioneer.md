Milk-V Pioneer
==============

The Milk-V Pioneer is a 64-core RISC-V workstation based on the SOPHGO SG2042
SoC (T-Head C920 cores).

This BSP targets the mainline Linux kernel (`linux-mainline`) and boots via
onboard SPI flash EDK2 (UEFI) into GRUB EFI. It also builds and deploys
M-mode SBI firmware (`fw_dynamic.bin`) from either OpenSBI (default) or
RustSBI.

How to Build
============

Clone and enable these repositories and layers:

* bitbake
* openembedded-core
  * meta
* meta-riscv

See [the Yocto Project](https://docs.yoctoproject.org/brief-yoctoprojectqs/index.html)
manual for details.

Set these variables in `conf/local.conf`:

* `MACHINE = "milkv-pioneer"`
* For local development/bring-up only (omit on networked or production systems,
  as `core-image-full-cmdline` enables OpenSSH):
  `EXTRA_IMAGE_FEATURES = "allow-empty-password empty-root-password allow-root-login post-install-logging"`

Build an image:

```
$ bitbake core-image-full-cmdline
```

How to Build - Using Kas
========================

```
$ kas build /path/to/meta-riscv/kas/milkv-pioneer.yml
```

Selecting and Deploying the SBI Firmware
========================================

By default, the build produces OpenSBI (`fw_dynamic.bin`) in `DEPLOY_DIR_IMAGE`
and stages a copy at `/riscv64/fw_dynamic.bin` on the 512 MiB FAT32 EFI System
Partition (ESP). To build and stage RustSBI (`rustsbi-fw_dynamic.bin`) instead,
set the following in `conf/local.conf`:

```
MILKV_PIONEER_SBI = "rustsbi"
```

Note that EDK2 already runs in S-mode on top of whatever M-mode SBI was loaded
earlier by ZSBL; EDK2 and GRUB do not execute `/riscv64/fw_dynamic.bin` from
the ESP:

* When booting via **onboard SPI flash EDK2** (for example with the `.wic`
  image flashed to NVMe or USB storage), the board runs the M-mode SBI stored
  in SPI flash. To run the Yocto-built SBI firmware instead, deploy
  `fw_dynamic.bin` (or `rustsbi-fw_dynamic.bin`) into your SPI flash firmware
  image or onto the ZSBL microSD boot medium.
* Both upstream OpenSBI 1.9 and RustSBI match the mainline SG2042 device tree
  bindings (`compatible = "sophgo,sg2042"` with `thead,c900-aclint-*` timer
  and IPI nodes). Replacing the M-mode SBI therefore requires a mainline-
  compatible SG2042 firmware DTB rather than legacy vendor `sophgo,mango` /
  `thead,c900-clint-*` DTBs.
* For microSD firmware boot, ZSBL checks the microSD FAT partition for
  `riscv64/conf.ini` first and falls back to SPI NOR if absent; refer to the
  SOPHGO SG2042 documentation for the exact microSD firmware layout (`fip.bin`,
  `zsbl.bin`, firmware DTB, and EDK2 `.fd`) supported by your ZSBL build.

Flashing the Image
==================

Write the generated `.wic.gz` image to an NVMe drive, USB storage, or microSD
card using `bmaptool`:

```
$ sudo bmaptool copy build/tmp/deploy/images/milkv-pioneer/core-image-full-cmdline-milkv-pioneer.rootfs.wic.gz /dev/sdX
```

Boot the Board
==============

1. Ensure the onboard SPI flash contains EDK2 (UEFI) firmware for Milk-V
   Pioneer.
2. Connect a USB-to-serial adapter to UART0 at `115200 8N1`:

```
$ tio -b 115200 /dev/ttyUSB0
```

3. Power on the board. EDK2 boots `/EFI/BOOT/bootriscv64.efi` (GRUB EFI) from
   the GPT EFI System Partition, which loads `/Image` and
   `/sg2042-milkv-pioneer.dtb` with `acpi=off` and mounts the ext4 rootfs by
   `PARTUUID`.
4. Note on NUMA: the static in-tree `sg2042-milkv-pioneer.dtb` has no `/memory`
   nodes, so booting with GRUB's `devicetree` replacement and `acpi=off` falls
   back to a single NUMA node. `CONFIG_NUMA=y` enables all 4 SG2042 NUMA nodes
   when booting with a firmware-provided DTB containing `/memory@*`
   `numa-node-id` properties.

Resources
=========

* [Milk-V Pioneer Documentation](https://milkv.io/docs/pioneer/overview)
* [RustSBI](https://github.com/rustsbi/rustsbi)
