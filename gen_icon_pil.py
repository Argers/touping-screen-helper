# -*- coding: utf-8 -*-
"""用 Pillow 生成投屏助手图标：app.ico / app_preview.png"""
from PIL import Image, ImageDraw

SIZE = 256
img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
d = ImageDraw.Draw(img)

# 圆角渐变背景（纵向紫渐变）
grad = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
gd = ImageDraw.Draw(grad)
for y in range(SIZE):
    t = y / SIZE
    r = int(0x6d * (1 - t) + 0x3b * t)
    g = int(0x5c * (1 - t) + 0x2f * t)
    b = int(0xff * (1 - t) + 0xd6 * t)
    gd.line([(0, y), (SIZE, y)], fill=(r, g, b, 255))
mask = Image.new("L", (SIZE, SIZE), 0)
ImageDraw.Draw(mask).rounded_rectangle([6, 6, SIZE - 6, SIZE - 6], radius=54, fill=255)
img.paste(grad, (0, 0), mask)

# 高光
hi = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
hd = ImageDraw.Draw(hi)
hd.rounded_rectangle([6, 6, SIZE - 6, SIZE * 0.55], radius=54, fill=(255, 255, 255, 42))
img = Image.alpha_composite(img, hi)
d = ImageDraw.Draw(img)

# 手机轮廓
d.rounded_rectangle([44, 74, 120, 192], radius=14, outline=(255, 255, 255, 255), width=11)
d.line([74, 86, 90, 86], fill=(255, 255, 255, 255), width=7)

# 箭头
d.line([132, 128, 182, 128], fill=(255, 255, 255, 255), width=12)
d.line([166, 114, 182, 128], fill=(255, 255, 255, 255), width=12)
d.line([166, 142, 182, 128], fill=(255, 255, 255, 255), width=12)

# 屏幕 + 底座
d.rounded_rectangle([150, 78, 216, 128], radius=9, outline=(255, 255, 255, 255), width=11)
d.line([183, 128, 183, 150], fill=(255, 255, 255, 255), width=11)
d.line([168, 152, 198, 152], fill=(255, 255, 255, 255), width=11)

img.save(r"E:\workbuddy\2026-12-15-11-56-21\app_preview.png")
img.save(r"E:\workbuddy\2026-12-15-11-56-21\app.ico", format="ICO",
         sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("图标已生成")
