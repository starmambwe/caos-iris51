# CAOS Iris Edition

**Android 10 on the Lava Iris 51 — installation, recovery and engineering notes**

Unofficial device adaptation of CAOS v224 / PHH Treble GSI. Revision 1.0 · 8 December 2026. Validated on one Lava Iris 51 using its original S130 boot and vendor firmware. This is a community documentation project, not an official Lava, Google, CAOS or PHH release.

> **Read this first.** Flashing can erase data, cause a boot loop or make a phone unusable. This is a legacy Android 10 build with an October 2020 security patch level, not a currently maintained or security-certified ROM. Do not use it for sensitive banking or confidential work on the assumption that working ADB or SELinux means it is secure. Only experiment on a device you own and can restore. Never use another owner's boot-chain, modem/NV, persist or userdata dumps. Do not disable authentication or verification to force compatibility. This documentation distributes no ROM binaries, Google apps or personal device backups.

## 1. Project overview

The goal was to make a low-memory Lava Iris 51 usable with Android 10, standard Google apps (not Android Go), functional video playback and properly authenticated USB debugging. The original CAOS GSI was too large for the phone's system partition. After rebuilding the filesystem, the old vendor firmware caused a linker failure; once corrected, YouTube and ADB required additional compatibility repairs.

| Problem | Working approach |
|---|---|
| GSI too large | Removed four selected applications and rebuilt a 1,400 MiB filesystem while verifying its contents and metadata. |
| Boot loop with S109 vendor | Restored the device's own original S130 boot/vendor combination; the S130 HIDL library exported the missing symbol. |
| YouTube decoder failure / green video | Added a labelled symbolic link to the existing VNDK-SP 27 HIDL memory implementation. |
| ADB stuck at `unauthorized` | Enabled RSA authentication from startup, used a SEQPACKET socket and repaired the lifecycle of the replacement ADB service. |

### Verified outcomes

- Android 10 booted on the tested Iris 51.
- YouTube playback was confirmed after the final ADB repair.
- The normal RSA fingerprint prompt appeared and the owner approved it.
- ADB reported `device`; `adb shell id` returned UID 2000 (`shell`).
- `ro.adb.secure=1`, `ro.secure=1`, `ro.debuggable=0`; SELinux reported `Enforcing`.
- Original `adbd` service stopped and `adbd_system` ran. ADB remained usable after a normal reboot.
- Standard Google apps were retained; no root was added by the final repair.

These are results from one device, not a full hardware, security, battery, telephony, app compatibility or USB mode certification. The image was not tested on every firmware revision, every USB mode, or other phone models. The modified image does not preserve the upstream image's cryptographic signature; a checksum is not a signature or proof of verified boot. Some PHH startup properties report a simulated device state, so reported lock/verified-boot properties alone are not proof of hardware enforcement.

## 2. Compatibility and prerequisites

| Attribute | Tested configuration |
|---|---|
| Device | Lava Iris 51 (`iris51`) |
| SoC / kernel | Spreadtrum/UNISOC SC7731E family; Linux 4.4.83, `armv7l` |
| RAM / advertised storage | 1 GB / 8 GB |
| Original Android | 8.1.0, S130 `LAVA_iris51_1_8_S130_INT_20J20`, build 42209 |
| Vendor | S130, VNDK 27 |
| GSI | CAOS v224, Android 10 / API 29, `arm-agN` |
| CPU / Binder | ARM32; Binder32-class image (inferred from the successful `arm` variant, not independently measured from the kernel config) |
| Layout | Legacy A-only, non-system-as-root (non-SAR), separate physical system and vendor partitions |
| System partition | 1,468,006,400 bytes (1,400 MiB) |
| Vendor partition | 314,572,800 bytes (300 MiB) |
| Host tools used | Windows PowerShell 5.1, ADB 37.0.3, fastboot 28.0.1-4986621, Ubuntu under WSL, e2fsprogs 1.47.2 |

The original device returned `ro.treble.enabled=true`. The image's `arm` designation is distinct from the `a64` designation used for ARM32 userspace with Binder64. Also distinguish A-only slots from the non-SAR filesystem layout: they are not universally synonymous. The GSI contains a legacy non-SAR filesystem; do not choose a variant solely by the existence or absence of A/B slots. See [Android GSI documentation][1] and [PHH's build conventions][2].

**Other phones:** a matching ARM32/Binder32/non-SAR layout, Treble support, VNDK compatibility and sufficient system capacity are only screening criteria. The vendor HIDL interfaces, kernel, USB init and boot policy must also match. An ARM32/Binder64 or ARM64 device needs a different GSI variant; A/B or SAR devices need a different installation layout. Treat all other models and firmware revisions as untested. Do not flash Iris 51 stock firmware on another device.

### Read-only preflight on the original OS

Enable Developer options and USB debugging using the phone's normal settings; unlock it and approve the computer's RSA fingerprint. Connect only the target device. In a PowerShell window in your own platform-tools directory:

```powershell
.\adb.exe devices -l
.\adb.exe shell getprop ro.product.device
.\adb.exe shell getprop ro.build.display.id
.\adb.exe shell getprop ro.vendor.build.fingerprint
.\adb.exe shell getprop ro.product.cpu.abilist
.\adb.exe shell uname -m
.\adb.exe shell getprop ro.treble.enabled
.\adb.exe shell getprop ro.vndk.version
.\adb.exe shell getprop ro.boot.slot_suffix
.\adb.exe shell getprop ro.build.system_root_image
.\adb.exe shell cat /proc/mounts
.\adb.exe shell cat /proc/partitions
```

Some properties may be blank on older Android releases. Confirm partition capacity using the actual partition map or a trusted stock firmware configuration; `df` reports filesystem capacity, not physical partition size. If supported by the device, inspect the kernel configuration for `CONFIG_ANDROID_BINDER_IPC_32BIT` (for example, `adb shell zcat /proc/config.gz`); absence of that file or setting is not conclusive on an old vendor kernel. If the device cannot be matched with confidence, stop rather than guessing.

### Recovery readiness

Before proceeding, have a full personal backup, a charged battery, reliable USB cable and device-specific stock firmware/recovery method. Keep your original boot, system, vendor, recovery and device-specific calibration/NV backups offline. The original S130 readback and the lower S109 PAC were retained privately in this project. UpgradeDownload R27.23.1902 successfully performed a full S109 restore in an earlier recovery incident, but S109's vendor was incompatible with this GSI. Full stock restore may erase data and repartition the device. Stock boot images are signed; avoid editing them. On this particular device the bootloader accepted fastboot system writes, even though unlock commands returned `Not implement`. This is not an unlock method for other devices; stop if the device does not legitimately permit flashing. Do not bypass a locked bootloader.

## 3. Upstream image and build identity

The upstream file is [CAOS v224 `caos-v224-201029-arm-agN.img.xz`][3], from eremitein's October 2020 TrebleGSI release. The original file used in this project was 580,961,272 bytes. Its recorded SHA-256 was:

```text
f192f36fc39e711fd1fad67fb956bc971b2d821bd5b90ce4cad1588ba68cd8d8
```

The final image was renamed and verified on 8 December 2026:

| Field | Value |
|---|---|
| Final local filename | `CAOS_Iris51_Android10_Final.img` |
| Previous build filename | `CAOS_v224_ADBLifecycleRepair.img` |
| Exact size | 1,468,006,400 bytes (1,400 MiB; 1.367 GiB) |
| SHA-256 | `68594b1726cd6950188fe64b308611c59cb9144b365085289302ae3d452bb2e0` |
| Filesystem | ext4 features, without journal; 4 KiB blocks |
| Distribution | Private reference image; no public binary download is supplied |

The checksum identifies the tested file, not every equivalent rebuild. New filesystem UUIDs, inode allocation and timestamps can cause different hashes. Record the SHA-256 of every new build and test it separately. The source archive is linked, not redistributed here. The archive's hash is from the original project log, not a new download performed for this guide.

## 4. Installing the already prepared image

This procedure is for the validated Iris 51 S130 configuration and a locally obtained, verified final image. If you do not have that image, see Section 5 for reconstruction. The publication package does not include it. Do not use a similarly named image from an untrusted mirror.

1. Confirm your backups and S130 firmware. If restoring stock first, verify your own exact firmware; do not blindly write raw NV, userdata, bootloader or vbmeta partitions. A verified stock restore and boot test are prerequisites if you have been experimenting with incompatible firmware.
2. In Windows, use the version of fastboot that has been tested on the device (28.0.1-4986621 in this case). The modern fastboot version was problematic with the legacy bootloader. Keep the required DLLs next to the executable. Put the verified image in the working directory.
3. Enter the bootloader through the normal device mechanism. If authorized ADB already works, `adb reboot bootloader` is appropriate. Otherwise use the manufacturer's recovery/bootloader procedure. Run `fastboot devices`; make sure the one connected device is yours. Capacity queries may be blank on this model: use the preflight partition check rather than assuming a blank response proves capacity.
4. Run the following PowerShell block only after confirming the exact model, firmware and capacity. It checks the image and writes **system only**. Replace the example fastboot path if your installation differs. Do not run it on a different model.

```powershell
& {
    $ErrorActionPreference = 'Stop'
    $FB = '.\legacy-fastboot\platform-tools\fastboot.exe'
    $Image = '.\CAOS_Iris51_Android10_Final.img'
    $Hash = '68594b1726cd6950188fe64b308611c59cb9144b365085289302ae3d452bb2e0'
    if ((Get-Item -LiteralPath $Image).Length -ne 1468006400) {
        throw 'Unexpected image size.'
    }
    if ((Get-FileHash -LiteralPath $Image -Algorithm SHA256).Hash -ne $Hash) {
        throw 'Image checksum mismatch.'
    }
    $Version = & $FB --version
    if ($LASTEXITCODE -ne 0 -or ($Version -join "`n") -notmatch '28\.0\.1-4986621') {
        throw 'Expected tested fastboot version.'
    }
    $Devices = @(& $FB devices | Where-Object { $_ -match '^\S+\s+fastboot\s*$' })
    if ($Devices.Count -ne 1) { throw 'Connect exactly one fastboot device.' }
    $Serial = ($Devices[0] -split '\s+')[0]
    Write-Host "Target: $Serial (verify this is your Iris 51)"
    if ((Read-Host 'Type FLASH IRIS51 after verifying S130 and backups') -cne 'FLASH IRIS51') { return }
    & $FB -s $Serial -S 64M flash system $Image
    if ($LASTEXITCODE -ne 0) { throw 'Flash failed; do not reboot blindly.' }
    & $FB -s $Serial reboot
    if ($LASTEXITCODE -ne 0) { throw 'Reboot command failed.' }
}
```

The old fastboot client may print `Invalid sparse file format at header magic` as it converts a raw image into sparse chunks. In the recorded successful flash all 22 chunks returned `OKAY` and the final command exited successfully. A warning is not a reason to ignore a failed write. For a **clean first installation**, enter stock recovery and perform a factory reset only after backing up all data; the reset destroys local app data. The final incremental ADB repair was tested without wiping userdata. Do not format arbitrary partitions or install a patched boot image as part of this procedure.

## 5. Engineering reconstruction: from upstream to the repaired GSI

This is a reconstruction recipe from the recorded successful workflow, not a newly executed end-to-end build. Run the stages on copies of files in a dedicated Linux workspace (Ubuntu/WSL with loop-mount support, Python 3, `xz`, `simg2img`, `e2fsprogs`, `readelf`). Use adequate free disk space (the project held more than 12 GiB of intermediates). All mount commands below target **image files**, never a physical disk. Work as an administrator of your own Linux environment, not as root on the phone. Never mount an untrusted image on a production machine. Unmount all images on failure and do not flash partial outputs.

### 5.1 Expand the image and inspect it

In a fresh Linux working directory containing the upstream archive:

```bash
set -euo pipefail
export LC_ALL=C
xz -t caos-v224-201029-arm-agN.img.xz
sha256sum caos-v224-201029-arm-agN.img.xz
# Compare against the recorded upstream SHA-256 in Section 3.
# Use a fresh directory; do not overwrite existing images.
xz -dc caos-v224-201029-arm-agN.img.xz > source.sparse.img
file source.sparse.img
# The actual tested archive expanded to an Android sparse image.
simg2img source.sparse.img source.raw.img
file source.raw.img
e2fsck -fn source.raw.img
dumpe2fs -h source.raw.img
```

Recorded sparse output: 1,673,298,176 bytes. Expanded raw output: 1,697,873,920 bytes; the ext4 filesystem had 407,958 blocks of 4,096 bytes. The expanded file included trailing data beyond the filesystem. A simple resize was not enough: the source's minimum resize geometry remained larger than the Iris 51 partition even after the four app removals. The rebuild below intentionally creates a new filesystem rather than retaining the old trailing signature/padding.

### 5.2 Reduce the filesystem footprint

Make a working copy of the raw image. Mount only that copy RW. Remove the following four directories after confirming they exist within the mounted image; do not remove the host's `/product` or `/system` directories.

| Relative directory | Removed app |
|---|---|
| `product/priv-app/Velvet` | Google Search / Assistant |
| `product/app/GoogleTTS` | Google text-to-speech |
| `product/app/talkback` | TalkBack accessibility service |
| `product/priv-app/AndroidAutoStub` | Android Auto stub |

Approximately 208 MiB was removed. TalkBack and Google TTS are accessibility functions: this particular size-reduction profile is inappropriate if the intended user relies on them. A different debloat profile would require rebuilding and re-testing. Keep Play Store, Play Services, Google Services Framework, the dialler, contacts, keyboard, launcher, SystemUI and framework files. No Go apps were substituted.

```bash
# Run in a fresh work directory as root; source.raw.img is kept intact.
set -euo pipefail
work=optimized.img
test ! -e "$work"
cp --sparse=always source.raw.img "$work"
mnt=$(mktemp -d)
trap 'if mountpoint -q "$mnt"; then umount "$mnt"; fi; rmdir "$mnt"' EXIT
mount -t ext4 -o loop,rw "$work" "$mnt"
for p in product/priv-app/Velvet product/app/GoogleTTS \
         product/app/talkback product/priv-app/AndroidAutoStub; do
    test -d "$mnt/$p" && test ! -L "$mnt/$p"
    case "$(realpath "$mnt/$p")" in "$mnt"/*) ;; *) exit 1;; esac
done
for p in product/priv-app/Velvet product/app/GoogleTTS \
         product/app/talkback product/priv-app/AndroidAutoStub; do
    rm -rf -- "$mnt/$p"
done
sync
umount "$mnt"
e2fsck -fn "$work"
```

The tested optimized filesystem contained 349,263 used blocks out of 407,958. `resize2fs -P` still estimated a minimum of 393,320 blocks (above the 358,400-block target), so a geometry rebuild was used. Keep the source backup until final runtime verification.

### 5.3 Rebuild to the physical system partition size

The original procedure mounted the optimized source read-only and used `mke2fs -d` to construct a fresh ext4 filesystem from its contents. These are the key recorded commands, with portable paths. Do not flash until the metadata comparison described below passes.

```bash
set -euo pipefail
export LC_ALL=C
src=$(mktemp -d)
dst=$(mktemp -d)
trap 'for p in "$dst" "$src"; do if mountpoint -q "$p"; then umount "$p"; fi; rmdir "$p"; done' EXIT
mount -t ext4 -o loop,ro,noload optimized.img "$src"
features=$(dumpe2fs -h optimized.img 2>/dev/null | sed -n 's/^Filesystem features:[[:space:]]*//p' | tr ' ' ',')
test -n "$features"
(set -o noclobber; : > rebuilt.img)
truncate -s 1468006400 rebuilt.img
mke2fs -t ext4 -b 4096 -I 256 -N 8192 -m 0 -L system \
  -O "none,$features" -E lazy_itable_init=0,root_owner=0:0 \
  -d "$src" rebuilt.img 358400
e2fsck -fn rebuilt.img
mount -t ext4 -o loop,ro,noload rebuilt.img "$dst"
# Compare source and destination before unmounting.
python3 verify_tree.py "$src" "$dst"
umount "$dst"
umount "$src"
e2fsck -fn rebuilt.img
sha256sum rebuilt.img
```

`verify_tree.py` in this documentation package compares entry paths, modes, UID/GID, symlink targets, file SHA-256, extended attributes including SELinux and capabilities, special device numbers and hardlink groups. It is a portable reconstruction of the recorded comparison, not a fresh test against the original ROM. It ignores timestamps and the filesystem-generated `lost+found` directory; the project did not establish timestamp equivalence. The test on the original rebuild reported 4,652 compared entries, 4,652 SELinux labels, three capability attributes, zero missing/extra/different entries and identical hardlink groups. The result used 349,404 of 358,400 blocks and had 8,996 free blocks (35.14 MiB). The `file` tool may label this filesystem as ext2 because it has no journal; its extents and actual feature flags identify its ext4-style layout. Do not add unrelated filesystem features that the legacy kernel may not support.

### 5.4 Resolve the vendor boot loop

With the lower S109 vendor installed, the GSI booted far enough to start some services but did not finish Android startup. Logs repeatedly referenced a missing C++ HIDL symbol:

```text
_ZN7android8hardware7details14gServiceSidMapE
```

Analysis of the actual vendor libraries using `readelf --dyn-syms --wide` found that the original S130 `libhidltransport.so` exported that symbol, while the S109 library did not. The tested solution was to use the device's own S130 vendor image and original boot firmware. This restored boot completion and eliminated the observed repeated missing-symbol errors. There were still some early service errors in the log; this is not a claim of perfect HAL compatibility. Do not transplant individual vendor libraries or stock partitions from a different phone. Use a device-specific stock restore process if you do not already have the matching original firmware.

### 5.5 Repair video playback

The legacy hardware decoder failed allocating shared-memory buffers; logs included `android.hidl.memory@1.0-impl.so`, `Could not fetch mapper for ashmem shared memory`, and `OMX.sprd.h264.decoder`. The Android 10 system contained the correct VNDK-SP 27 implementation but lacked an unversioned compatibility path required by the old vendor stack.

The working repair creates:

```text
/system/lib/vndk-sp/hw/android.hidl.memory@1.0-impl.so
    -> /system/lib/vndk-sp-27/hw/android.hidl.memory@1.0-impl.so
```

Apply on an offline copy of the rebuilt image, not on the live phone. The script `patch_image.py` supplied with this package reproduces this link and preserves the relevant SELinux labels, then applies the secure ADB configuration described below. It refuses an existing output and requires the caller to supply the input image checksum. The resulting candidate still requires hardware testing; do not assume other decoder failures share this cause.

### 5.6 Repair ADB authentication without adding root

The first observed failure was a successful USB connection followed by `unauthorized`. Recreating Windows ADB keys and revoking authorisations did not solve it. The host trace showed the phone sending an AUTH token, the host replying with a signature, a further challenge and the host sending its RSA public key. The phone did not display the expected fingerprint dialog. The ordinary Developer options confirmation dialogs still worked.

Offline inspection found that `build.prop` (two occurrences) and `etc/prop.default` (one occurrence) originally set `ro.adb.secure=0`. The PHH secure-mode startup script later set it to `1` and restarted `adbd`. Starting with authentication already enabled removes an inconsistent initial configuration. This change alone did not solve the issue.

Next, the stock and PHH init definitions declared a STREAM socket. The actual Android 10 framework bytecode used a reserved `adbd` LocalSocket with SEQPACKET framing. Android 10's upstream [init service definition][4] and [framework implementation][5] corroborate this. Changing the socket type alone was insufficient. A competing stock service could be stopped while the replacement still ran, leaving the shared authentication pathname missing or otherwise unusable. The previous diagnostic reported the replacement running but no socket visible to the terminal app (its access was restricted, so that result alone was not conclusive). The final service lifecycle change was the successful intervention; the precise timing of every internal failure was not directly traced.

The working init configuration, recovered from the actual repair builder, is supplied as `patches/adbd.rc`. It uses the existing system ADB binary, SELinux domain and system-owned `seqpacket` socket. After boot completion, for ten ADB-enabled USB modes it stops a running/restarting stock daemon, **restarts** the system daemon when the original stops, and starts it if stopped. For non-ADB modes it stops the replacement. Restarting, rather than simply starting, was the key change intended to recreate the shared socket after stock service cleanup. All ten modes are configured; only the reported normal USB debugging flow was actually tested.

The patch deliberately retains the PHH secure marker and startup script, native ADB binary, framework, SELinux policy, and SystemUI. It never installs `su`, changes root privileges, preauthorises unknown computers, disables RSA or modifies the signed boot image. The original repair used `debugfs` to replace `/etc/init/adbd.rc` offline and checked the resulting file contents, owner, mode and SELinux label. The reconstruction script instead edits the existing inode in a mounted image and checks its metadata; this is a new implementation of the same changes, not the exact historical builder execution.

### 5.7 Create the combined candidate

From the repository directory, with the unmodified `rebuilt.img` created in Section 5.3, use your independently verified rebuilt SHA-256:

```bash
# First compare the rebuilt tree and confirm e2fsck -fn is clean.
sha256sum rebuilt.img
# Replace VERIFIED_REBUILT_SHA256 with that verified 64-character digest.
sudo python3 patch_image.py rebuilt.img candidate.img --sha256 VERIFIED_REBUILT_SHA256
```

The script never flashes a device. It copies the input, verifies the source remains intact and performs a read-only filesystem check. The changes are three new filesystem entries (`lib/vndk-sp`, `lib/vndk-sp/hw`, and the symlink) and three existing files (`build.prop`, `etc/prop.default`, `etc/init/adbd.rc`). The candidate is a new image with a new checksum; the exact historical final hash need not match. Review and validate the candidate using the checklist below before adapting the install block to that candidate's independently recorded hash. For the exact historical image, use Section 4 unchanged. The scripts in this package are untested on the original source image here; verify them on a disposable copy.

## 6. Post-installation tests

When Android fully boots, unlock the phone, turn on Developer options and USB debugging, and connect the trusted PC. ADB on the tested Windows host worked with the legacy backend:

```powershell
$env:ADB_USB_LEGACY = '1'
$env:ADB_LIBUSB = '0'
.\adb.exe kill-server
.\adb.exe start-server
.\adb.exe devices -l
```

If the server was not running, the initial `kill-server` connection refusal is not a fault. Approve the RSA fingerprint shown on your phone only if you recognise the computer. If no prompt appears, try toggling USB debugging off/on, revoke previous authorisations if appropriate, and reconnect. Do not disable ADB security. If it remains unauthorized, collect diagnostics instead of repeatedly flashing blindly.

```powershell
.\adb.exe shell getprop sys.boot_completed
.\adb.exe shell id
.\adb.exe shell getprop ro.adb.secure
.\adb.exe shell getprop ro.secure
.\adb.exe shell getprop ro.debuggable
.\adb.exe shell getprop init.svc.adbd
.\adb.exe shell getprop init.svc.adbd_system
.\adb.exe shell getenforce
```

| Test | Expected on the tested final configuration |
|---|---|
| `adb devices -l` | `device` after normal authorisation |
| `sys.boot_completed` | `1` |
| `id` | `uid=2000(shell)`; not root |
| `ro.adb.secure` / `ro.secure` | `1` / `1` |
| `ro.debuggable` | `0` |
| `init.svc.adbd` | `stopped` |
| `init.svc.adbd_system` | `running` |
| `getenforce` | `Enforcing` |

The shell may be denied permission to list `/dev/socket/adbd`; that alone is not a failure. Reboot with `adb reboot`, unlock after boot, and repeat `adb devices -l`, `adb shell id`, `getprop ro.adb.secure` and `getenforce`. Test video and sound in YouTube. These passed in the project. Also independently test calls/SMS, mobile data, Wi-Fi, camera, microphone, storage/MTP, Bluetooth, charging, suspend, screen lock, accessibility, and repeated USB reconnects before relying on the device; results for those are not established here. Disable USB debugging when not required.

## 7. Troubleshooting and rollback

| Symptom | Next action |
|---|---|
| Fastboot not detected | Check the cable, drivers, bootloader mode and tool version. Do not issue a write until the correct target is identified. |
| Image too large | Compare exact partition bytes and filesystem geometry. Do not repartition to force a fit. |
| Stuck on boot logo / boot animation | Verify S130 boot/vendor compatibility; use stock recovery and backups. Check logcat if authorized ADB is available. Do not repeatedly flash unrelated partitions. |
| Missing HIDL symbol | Inspect vendor version and actual symbols with `readelf`; restore your matching stock vendor rather than mixing versions blindly. |
| Green video / media decoder error | Check the actual OMX/HIDL logs and link target; other decoder faults may require a different fix. |
| ADB unauthorized | Check normal approval flow and `ADB_TRACE=auth,transport,usb,packets`; stop tracing with Ctrl+C. Redact serials, host keys and private paths before sharing. |
| Bank or payment app rejects device | Do not spoof integrity or disable its security checks. Use a supported, up-to-date certified device. |

If the custom system cannot boot, restore the original system with the known-compatible fastboot procedure or the device's documented stock recovery route. If boot or vendor have been changed, restore only the matching verified stock images required for your own device. Full PAC restoration is a last resort and may wipe/repartition. The S109 PAC was a proven emergency recovery option on the tested unit, not a compatible baseline for this particular GSI. Never share or flash someone else's NV, modem calibration, persist, identity or userdata partitions. If you cannot establish a safe recovery route, do not flash in the first place.

## 8. Publishing this work

Start with a public GitHub repository named `caos-iris51` or `caos-iris-edition`. The repository should contain this README, the documentation HTML, scripts, patch configuration and a compatibility/testing record, not the original device dumps or a complete GApps ROM. You can also link the repository from a device-specific XDA or Android development forum post. Request testers to report exact model, vendor build, architecture, partition layout and pass/fail results without private identifiers.

Google Mobile Services is separate from AOSP and licensed by Google ([official GMS information][6]). The tested image includes proprietary Google components. Availability of an upstream community build does not establish your right to redistribute its binaries or to publish OEM firmware. **Publish documentation, your own scripts and patch configuration first.** Link the original project instead of rehosting its binaries; verify upstream terms, applicable notices, source obligations and redistribution permissions before publishing any binary. An independently tested vanilla/AOSP-only edition is another possible future project, but no such edition was built or validated here. Credit CAOS and PHH; preserve any applicable upstream notices and choose a licence only for material you have the right to license. No project-wide license is asserted by this draft.

GitHub supports a public README without a web server. For a website, upload the source-only package files to the repository root, then use **Settings → Pages → Build and deployment → Deploy from a branch → main → /(root)**. This package includes `index.html` as a self-contained offline/web version. GitHub will provide the Pages URL after deployment. See [publishing source instructions][7]. No account or repository is created by this documentation.

The 1.367 GiB final image fits under GitHub Releases' per-asset limit of 2 GiB, but is inappropriate for normal Git commits or a Pages site ([Releases][8], [large files][9], [Pages limits][10]). Size eligibility is not redistribution permission. Do not upload the GApps binary unless licensing and privacy issues are resolved. If publishing a permitted binary later, use a tagged Release, a SHA-256 checksum file, exact device prerequisites and a clearly labelled experimental support matrix.

### Suggested release notes / forum introduction

> CAOS Iris Edition documents a community adaptation of CAOS v224 (Android 10) for the Lava Iris 51 with S130 vendor firmware. The project fits the ROM into the 1,400 MiB system partition, resolves a legacy HIDL video playback issue, and restores normal RSA-authenticated ADB using a corrected init socket/service lifecycle. Validated on one Iris 51, including a reboot and YouTube playback. The published repository contains documentation and patches only; other models and firmware builds remain untested. Follow the recovery and licensing notes before experimenting.

### Acknowledgements and references

Credit to eremitein (CAOS/TrebleGSI), Pierre-Hugues Husson / phhusson and the PHH Treble project, the Android Open Source Project contributors, and the Iris 51 owner who performed the device testing. The engineering observations and recorded hashes come from the project's local build and device test logs, not from an upstream claim of Iris 51 support. Public references checked 8 December 2026:

1. [Android GSI guidance][1] — architecture and vendor compatibility.
2. [PHH Treble project and build conventions][2] — upstream community work; see also [Binder discussion][11].
3. [Original CAOS download][3] — v224 `arm-agN` archive.
4. [AOSP Android 10 USB init configuration][4] — SEQPACKET socket.
5. [AOSP AdbDebuggingManager implementation][5] — framework authentication socket.
6. [Google Mobile Services][6] — licensing distinction from AOSP.
7. [GitHub Pages publishing][7], [Releases][8], [large files][9] and [Pages limits][10].

[1]: https://developer.android.com/topic/generic-system-image
[2]: https://github.com/phhusson/treble_experimentations
[3]: https://sourceforge.net/projects/treblerom/files/CAOS/2020.10.29/caos-v224-201029-arm-agN.img.xz/download
[4]: https://android.googlesource.com/platform/system/core/+/refs/heads/android10-dev/rootdir/init.usb.rc
[5]: https://android.googlesource.com/platform/frameworks/base/+/5fc73bcc5d414b9b25ec3e34f9220486bae7e0d0/services/core/java/com/android/server/adb/AdbDebuggingManager.java
[6]: https://www.android.com/gms/
[7]: https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site
[8]: https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases
[9]: https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github
[10]: https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits
[11]: https://github.com/phhusson/treble_experimentations/issues/2582
