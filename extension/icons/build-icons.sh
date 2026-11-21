#!/bin/sh
# Tạo lại bộ icon của extension từ ảnh nguồn (source/icon-source.jpeg).
# Chạy: sh extension/icons/build-icons.sh   (từ thư mục bất kỳ; cần ImageMagick 7 `magick`)
#
# Bộ trộn:
#   icon-16.png, icon-32.png, icon-popup-64.png  bản bỏ hai mũi tên xám (thanh công cụ, header popup)
#   icon-48.png, icon-128.png                    bản nguyên gốc (chrome://extensions)
set -eu

# Màu nền trắng của ảnh nguồn và độ sai lệch khi loang từ 4 góc để tách nền.
# Chữ trắng nằm trong các ô màu nên không bị loang tới.
BG_FUZZ="10%"
# Màu hai mũi tên xám trong ảnh nguồn và độ sai lệch khi xoá chúng ở bản cỡ nhỏ.
# Đổi ảnh nguồn thì đo lại màu mũi tên (vd. `magick src.jpeg -format '%[pixel:p{700,200}]' info:`).
ARROW_COLOR="rgb(172,180,193)"
ARROW_FUZZ="14%"
# Phần đệm quanh hai ô sau khi cắt sát (tỉ lệ theo cạnh dài).
PAD="1.04"

DIR=$(cd "$(dirname "$0")" && pwd)
SRC="$DIR/source/icon-source.jpeg"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

command -v magick >/dev/null 2>&1 || { echo "Cần ImageMagick 7 (brew install imagemagick)" >&2; exit 1; }
[ -f "$SRC" ] || { echo "Không thấy ảnh nguồn: $SRC" >&2; exit 1; }

W=$(magick identify -format '%w' "$SRC")
H=$(magick identify -format '%h' "$SRC")
X=$((W - 1)); Y=$((H - 1))

# 1. Tách nền: loang từ 4 góc thành trong suốt, rồi co alpha 1 px để bỏ quầng sáng ở mép.
magick "$SRC" -alpha set -fuzz "$BG_FUZZ" -fill none \
  -draw "color 0,0 floodfill" -draw "color $X,0 floodfill" \
  -draw "color 0,$Y floodfill" -draw "color $X,$Y floodfill" \
  -channel A -morphology Erode Disk:1 +channel "$TMP/full.png"

# Tự kiểm alpha trên ảnh đã tách nền (toạ độ theo ảnh nguồn 1024x1024 hiện tại):
# góc phải là 0; nền ô xanh, nền ô cam, chữ "A", chữ "Ă" phải là 1.
magick "$TMP/full.png" -format \
  'alpha: góc=%[fx:p{0,0}.a] ô-xanh=%[fx:p{100,500}.a] ô-cam=%[fx:p{900,480}.a] chữ-A=%[fx:p{300,363}.a] chữ-Ă=%[fx:p{728,722}.a]\n' info:

# 2. Bản bỏ mũi tên. Cùng khung cắt với bản gốc vì mũi tên nằm trong khung bao của hai ô.
magick "$TMP/full.png" -fuzz "$ARROW_FUZZ" -fill none -opaque "$ARROW_COLOR" "$TMP/noarrow.png"

# 3. Khung cắt vuông chung: lấy khung sát của bản gốc, đệm PAD, áp cho cả hai bản.
CROP=$(magick "$TMP/full.png" -format '%@' info:)   # WxH+X+Y
square() {
  magick "$1" -crop "$CROP" +repage -background none -gravity center \
    -extent "%[fx:round(max(w,h)*$PAD)]x%[fx:round(max(w,h)*$PAD)]" "$2"
}
square "$TMP/full.png" "$TMP/full-sq.png"
square "$TMP/noarrow.png" "$TMP/noarrow-sq.png"

# 4. Thu nhỏ (Lanczos), ghi PNG RGBA, bỏ metadata để lần chạy nào cũng ra file giống hệt.
out() {
  magick "$1" -filter Lanczos -resize "$2x$2" -strip \
    -define png:color-type=6 -define png:exclude-chunks=date,time "PNG32:$DIR/$3"
}
out "$TMP/noarrow-sq.png" 16 icon-16.png
out "$TMP/noarrow-sq.png" 32 icon-32.png
out "$TMP/noarrow-sq.png" 64 icon-popup-64.png
out "$TMP/full-sq.png" 48 icon-48.png
out "$TMP/full-sq.png" 128 icon-128.png

for f in icon-16.png icon-32.png icon-popup-64.png icon-48.png icon-128.png; do
  magick identify -format "%f %wx%h %[channels]\n" "$DIR/$f"
done
