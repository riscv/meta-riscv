Milk-V Pioneer
==============

The Milk-V Pioneer is a 64-core RISC-V workstation based on the SOPHGO SG2042
SoC (T-Head C920 cores).

This BSP targets the mainline Linux kernel (`linux-mainline`) and boots via
onboard SPI flash EDK2 (UEFI) into GRUB EFI. It also builds and deploys
M-mode SBI firmware (`fw_dynamic.bin` or `rustsbi-fw_dynamic.bin`) from either
OpenSBI (default) or RustSBI.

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
* For local development/bring-up only (omit on networked or production systems):
  `EXTRA_IMAGE_FEATURES = "allow-empty-password empty-root-password allow-root-login post-install-logging"`

Build an image:

```
$ bitbake core-image-minimal
```

How to Build - Using Kas
========================

```
$ kas build /path/to/meta-riscv/kas/milkv-pioneer.yml
```

Selecting and Deploying the SBI Firmware
========================================

By default, the build produces OpenSBI (`fw_dynamic.bin`) in `DEPLOY_DIR_IMAGE`
(it is not placed on the ESP). To build RustSBI (`rustsbi-fw_dynamic.bin`)
instead, set the following in `conf/local.conf`:

```
PREFERRED_PROVIDER_virtual/sbi = "rustsbi"
```

Note that EDK2 already runs in S-mode on top of whatever M-mode SBI was loaded
earlier by ZSBL:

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
  `riscv64/conf.ini` first without touching SPI NOR. A working microSD FAT
  partition layout for `SOPHGO ZSBL v4.0.0` + EDK2 is:

  * `fip.bin` (ARM A53 BL2) and `zsbl.bin` (RISC-V ZSBL) at the partition root
  * `riscv64/fw_dynamic.bin` (copied from `DEPLOY_DIR_IMAGE`)
  * `riscv64/MilkV-Pioneer.fd` (EDK2 UEFI firmware)
  * `riscv64/sg2042-milkv-pioneer-fw.dtb` (mainline-compatible firmware DTB)
  * `riscv64/conf.ini` pointing ZSBL to the firmware DTB and EDK2:

```ini
[sophgo-config]

[devicetree]
name = sg2042-milkv-pioneer-fw.dtb

[kernel]
name = MilkV-Pioneer.fd

[eof]
```

  Note that ARM BL2 (`fip.bin`) and EDK2's `PciHostBridgeDxe` expect
  `compatible = "sophgo,cdns-pcie-host", "sophgo,sg2042-pcie-host"`,
  `cdns,max-outbound-regions`, and `socket-id`/`pcie-id`/`link-id` on the three
  enabled PCIe controllers (`pcie@7060000000`, `pcie@7062000000`,
  `pcie@7062800000`). Do not pass an unmodified mainline kernel DTB directly to
  `fip.bin`/EDK2; apply a firmware overlay adding those PCIe properties (and
  `/pmu` for SBI PMU counters) to `sg2042-milkv-pioneer.dtb` via `fdtoverlay`.

Flashing the Image
==================

Write the generated `.wic.gz` image to an NVMe drive, USB storage, or microSD
card using `bmaptool`:

```
$ sudo bmaptool copy build/tmp/deploy/images/milkv-pioneer/core-image-minimal-milkv-pioneer.rootfs.wic.gz /dev/sdX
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
4. **Enabling all 4 NUMA nodes** (`CONFIG_NUMA=y` is enabled in the kernel):
   the static in-tree `sg2042-milkv-pioneer.dtb` omits `/memory@*` nodes
   (installed RAM varies by board), so booting with GRUB's `devicetree`
   replacement and `acpi=off` falls back to 1 NUMA node. To enable all 4 SG2042
   NUMA nodes, either:

   * **Apply a board-RAM DT overlay** to `/boot/sg2042-milkv-pioneer.dtb` with
     `fdtoverlay` (example for a 128 GiB Pioneer with 4 x 32 GiB DDR channels;
     adjust `reg` sizes for other RAM configurations):

```dts
/dts-v1/;
/plugin/;

&{/} {
    memory@0          { device_type = "memory"; reg = <0x00 0x00000000 0x08 0x00000000>; numa-node-id = <0>; };
    memory@800000000  { device_type = "memory"; reg = <0x08 0x00000000 0x08 0x00000000>; numa-node-id = <1>; };
    memory@1000000000 { device_type = "memory"; reg = <0x10 0x00000000 0x08 0x00000000>; numa-node-id = <2>; };
    memory@1800000000 { device_type = "memory"; reg = <0x18 0x00000000 0x08 0x00000000>; numa-node-id = <3>; };
};
```

   * **Pass through a mainline-compatible firmware DTB**: if your microSD or
     SPI flash firmware already provides a mainline-compatible SG2042 DTB
     (populated with `/memory@*` by ZSBL), remove the `devicetree` line from
     `/boot/EFI/BOOT/grub.cfg` (or omit `dtb=` in a custom `.wks`).

Resources
=========

* [Milk-V Pioneer Documentation](https://milkv.io/docs/pioneer/overview)
* [RustSBI](https://github.com/rustsbi/rustsbi)
