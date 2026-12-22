#!/system/bin/sh
# maOS (docs/CRDROID.md, "Wi-Fi: no scan while connected"): writes the Wi-Fi
# driver's settings again at every start, from the ROM's own file plus one
# line. Magisk runs this before it mounts the modules, so ROM is the untouched
# file and a crDroid update is followed by itself.
MOD=${0%/*}
ROM=/vendor/etc/wifi/WCNSS_qcom_cfg.ini
OUT=$MOD/system/vendor/etc/wifi/WCNSS_qcom_cfg.ini
mkdir -p "${OUT%/*}"
rm -f "$OUT"
# The driver reads nothing past the END line.
sed -e '/^gEnableConnectedScan=/d' -e 's/^END[[:space:]]*$/gEnableConnectedScan=0\nEND/' "$ROM" > "$OUT.new"
# Not exactly what is expected: leave the ROM's file alone, never a broken Wi-Fi.
if [ "$(grep -c '^gEnableConnectedScan=0$' "$OUT.new")" = 1 ] && [ "$(wc -l < "$OUT.new")" -ge "$(wc -l < "$ROM")" ]; then
  chmod 644 "$OUT.new"
  chcon u:object_r:vendor_configs_file:s0 "$OUT.new"
  mv "$OUT.new" "$OUT"
else
  rm -f "$OUT.new"
fi
