#!/usr/bin/env bash
# 投屏黑屏助手 APK 手动编译脚本（无 gradle）
set -e
cd "$(dirname "$0")"

BT=/e/REA_Tools/tools/Android/Sdk/build-tools/35.0.0
AAPT2=$BT/aapt2.exe
D8=$BT/d8.bat
ZIPALIGN=$BT/zipalign.exe
APKSIGNER=$BT/apksigner.bat
JAVAC=/e/REA_Tools/tools/Android/jdk-21/bin/javac.exe
KEYTOOL=/e/REA_Tools/tools/Android/jdk-21/bin/keytool.exe
AJAR_W='E:\REA_Tools\tools\Android\Sdk\platforms\android-35\android.jar'
APIJAR_W='E:\workbuddy\2026-12-15-11-56-21\_apk\libs\shizuku-api\classes.jar'
PROVIDERJAR_W='E:\workbuddy\2026-12-15-11-56-21\_apk\libs\shizuku-provider\classes.jar'

echo "[1/7] 清理构建目录"
py -3.12 -c "import shutil;[shutil.rmtree(p,ignore_errors=True) for p in ('build/gen','build/classes','build/dex')]"
mkdir -p build/gen build/classes build/dex

echo "[2/7] aapt2 compile 资源"
"$AAPT2" compile --dir res -o build/res/compiled.zip

echo "[3/7] aapt2 link 生成 R.java + base.apk"
"$AAPT2" link -o build/base.apk \
  -I 'E:\REA_Tools\tools\Android\Sdk\platforms\android-35\android.jar' \
  --manifest AndroidManifest.xml --java build/gen \
  --min-sdk-version 24 --target-sdk-version 35 \
  build/res/compiled.zip

echo "[4/7] javac 编译 Java"
CP="$AJAR_W;$APIJAR_W;$PROVIDERJAR_W"
SRCS=$(find src build/gen -name "*.java" | tr '/' '\\')
"$JAVAC" -source 8 -target 8 -encoding UTF-8 \
  -bootclasspath "$AJAR_W" -classpath "$CP" \
  -d build/classes $SRCS > build/javac.log 2>&1
if grep -qE "错误:|error:" build/javac.log; then
  echo "!!! javac 编译失败，错误如下："
  grep -E "错误:|error:" build/javac.log
  exit 1
fi
echo "  javac OK, class 文件数: $(find build/classes -name '*.class' | wc -l)"

echo "[5/7] d8 生成 classes.dex（含 Shizuku wrapper 类）"
CLASS_FILES=$(find build/classes -name "*.class" | tr '/' '\\')
"$D8" --lib 'E:\REA_Tools\tools\Android\Sdk\platforms\android-35\android.jar' \
  --output build/dex $CLASS_FILES libs/shizuku-api/classes.jar libs/shizuku-provider/classes.jar 2>&1 | tail -8

echo "[6/7] 把 dex + assets 塞进 apk（Python zipfile）"
cp build/base.apk build/unsigned.apk
py -3.12 - <<'PY'
import zipfile
z = zipfile.ZipFile('build/unsigned.apk', 'a', zipfile.ZIP_DEFLATED)
z.write('build/dex/classes.dex', 'classes.dex')
z.write('assets/screenctl.jar', 'assets/screenctl.jar')
z.close()
print('dex + assets 已写入')
PY

echo "[7/7] zipalign + 签名"
if [ ! -f debug.keystore ]; then
  "$KEYTOOL" -genkeypair -v -keystore debug.keystore -alias castctrl \
    -keyalg RSA -keysize 2048 -validity 10000 \
    -storepass android -keypass android \
    -dname "CN=CastCtrl, OU=Dev, O=CastCtrl, L=NA, ST=NA, C=CN" >/dev/null 2>&1
fi
rm -f build/aligned.apk
"$ZIPALIGN" -f 4 build/unsigned.apk build/aligned.apk
"$APKSIGNER" sign --ks debug.keystore --ks-key-alias castctrl \
  --ks-pass pass:android --key-pass pass:android \
  --out build/CastCtrl.apk build/aligned.apk 2>&1 | tail -3

echo ""
echo "=== 完成 ==="
ls -l build/CastCtrl.apk
"$AAPT2" dump badging build/CastCtrl.apk 2>&1 | head -5
