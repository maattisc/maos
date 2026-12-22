#!/bin/bash
# Builds the family console's kernel with the USB port power switch
# (vbus_hold_off.patch, docs/CRDROID.md "The kernel").
#
# On Linux (Ubuntu in WSL works), as root:
#   bash tools/kernel/build.sh <config.gz from the console>
# The console's config: adb exec-out 'su -c "cat /proc/config.gz"' > config.gz
#
# Kernel: crDroid's own (android_kernel_xiaomi_sdm660, branch BRANCH below),
# compiler: AOSP's clang CLANG (the one crDroid uses, TARGET_KERNEL_CLANG_VERSION).
# Out: $WORK/src/out/arch/arm64/boot/Image (uncompressed; magiskboot puts it
# in the boot image, see docs/CRDROID.md).
set -euo pipefail

CONFIG=$(readlink -f "${1:?usage: build.sh <config.gz>}")
PATCH=$(readlink -f "$(dirname "$0")/vbus_hold_off.patch")
BRANCH=${BRANCH:-17.0}
CLANG=${CLANG:-clang-r596125}
WORK=${WORK:-$HOME/maos-kernel}
mkdir -p "$WORK" && cd "$WORK"

if ! command -v aarch64-linux-gnu-ld >/dev/null; then
  apt-get update -qq
  DEBIAN_FRONTEND=noninteractive apt-get install -y -qq build-essential bc bison flex libssl-dev \
    libelf-dev cpio kmod git python3 curl xz-utils lz4 binutils-aarch64-linux-gnu \
    gcc-aarch64-linux-gnu gcc-arm-linux-gnueabi >/dev/null
fi

# Google's archive link refuses a folder this big: partial clone instead.
if [ ! -x "$CLANG/bin/clang" ]; then
  rm -rf aosp-clang "$CLANG"
  git clone -q --filter=blob:none --no-checkout --depth 1 \
    https://android.googlesource.com/platform/prebuilts/clang/host/linux-x86 aosp-clang
  git -C aosp-clang sparse-checkout set --no-cone "/$CLANG/"
  git -C aosp-clang checkout -q
  mv "aosp-clang/$CLANG" "$CLANG" && rm -rf aosp-clang
fi

if [ ! -d src/.git ]; then
  git clone -q --depth 1 -b "$BRANCH" https://github.com/crdroidandroid/android_kernel_xiaomi_sdm660 src
fi
cd src
git checkout -q -- drivers/usb/pd/policy_engine.c
git apply "$PATCH"
echo "kernel $(git log -1 --format='%h %cd') + vbus_hold_off"

export PATH="$WORK/$CLANG/bin:$PATH"
MK=(make -j"$(nproc)" O=out ARCH=arm64 LLVM=1 LLVM_IAS=1
    CC=clang CROSS_COMPILE=aarch64-linux-gnu- CROSS_COMPILE_ARM32=arm-linux-gnueabi-
    CLANG_TRIPLE=aarch64-linux-gnu- KBUILD_BUILD_USER=build-user KBUILD_BUILD_HOST=build-host)
mkdir -p out
gzip -dc "$CONFIG" > out/.config
"${MK[@]}" olddefconfig >/dev/null
"${MK[@]}" >/dev/null
cat out/include/generated/utsrelease.h
ls -l out/arch/arm64/boot/Image
