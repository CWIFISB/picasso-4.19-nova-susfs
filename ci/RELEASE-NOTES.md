Rebuilt from the existing acgmnc picasso device project rather than the previous MiCode SUSFS port.

- Device project: acgmnc/BakaSU-Redmi-K30-5G-Driftwood, sukisu-nova, 0a61b07448051d4cad2f871ca7441504263a5c81.
- Kernel: Akitlove/android_kernel_xiaomi_sm7250, susfs-miui, edfcb8d2432ae4df6001bdd486a893a1a4c82e5e (4.19.325).
- Nova: official SukiSU-Nova/SukiSU-Nova builtin-new, 5a3ec4145059ed2c4f22c70a16a28a616e104c33, the branch head checked for this build. This is a source snapshot, not a claim that a future branch head will remain identical.
- SUSFS: the existing device project's v2.3.0 port. Four compatibility stubs for newer APIs are retained from the project; they do not implement full SUSFS v2.4 functionality.
- Toolchain: ZyC Clang 23.0.0git-20260130, LLVM b52591b329ba3a3085041b2452edcd3c27556ca8, matching the compiler revision in the project's configuration.
- The same workflow also rebuilds the author's reference Nova archive as a build control. Both lanes must pass before publishing this latest-source image.
- Original project device configuration, hooks and SUSFS installation are retained. The latest lane preserves Nova's upstream 4.19 KPM capability guard; no KernelPatch image injection is performed.
- Boot header v2, original user-provided official ramdisk and DTB, and a recalculated AVB hash footer. Packaging checks are included in verification-manifest.json.

NOT DEVICE-BOOT-TESTED. The author's documented ROM evidence covers HyperOS Android 14 and 17. MIUI Android 12 on Redmi K30i is not independently verified. The previous custom 4.19.113 image bootlooped; this release is a different source route, not a proven fix for that bootloop. Build success and successful image verification do not prove vendor-module ABI compatibility or successful boot.

Download boot.img and boot.img.sha256 from this Release and keep the official stock boot available for recovery. Reference image and full build logs are retained in Actions evidence; they are not labelled as latest Nova.