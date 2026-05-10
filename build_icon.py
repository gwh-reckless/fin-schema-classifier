"""
从 financial-data-classification-icon.svg 的矢量元素用 PIL 复刻生成 ICO
"""
from PIL import Image, ImageDraw


def draw_icon(size: int) -> Image.Image:
    """按 SVG 的 256x256 viewBox 比例在指定尺寸下绘制图标"""
    scale = size / 256.0

    def s(v):
        return v * scale

    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # 底版深色圆角矩形 (rx=48)
    d.rounded_rectangle([0, 0, size, size], radius=int(s(48)), fill="#0F172A")

    # 文档主体 (x=52 y=64 w=110 h=128 rx=14)
    d.rounded_rectangle(
        [s(52), s(64), s(52 + 110), s(64 + 128)],
        radius=int(s(14)), fill="#DBEAFE",
    )

    # 文档上的三条文本行
    d.rounded_rectangle([s(68), s(84), s(68 + 62), s(84 + 14)], radius=int(s(5)), fill="#2563EB")
    d.rounded_rectangle([s(68), s(110), s(68 + 80), s(110 + 10)], radius=int(s(5)), fill="#60A5FA")
    d.rounded_rectangle([s(68), s(128), s(68 + 72), s(128 + 10)], radius=int(s(5)), fill="#93C5FD")

    # 右下的勾选圆 (cx=178 cy=126 r=34)
    cx, cy, r = s(178), s(126), s(34)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill="#FFFFFF", outline="#2563EB",
              width=max(1, int(s(8))))
    # 绿色对勾: 164,126 -> 174,136 -> 192,114
    check_w = max(2, int(s(8)))
    d.line([(s(164), s(126)), (s(174), s(136)), (s(192), s(114))],
           fill="#10B981", width=check_w, joint="curve")

    # 顶部盾牌 + ¥
    # path: M128 26 L162 40 V70 曲线 -> 简化为多边形 + 圆角底
    shield = [
        (s(128), s(26)),
        (s(162), s(40)),
        (s(162), s(70)),
        (s(128), s(119)),  # 底尖
        (s(94), s(70)),
        (s(94), s(40)),
    ]
    d.polygon(shield, fill="#F59E0B")

    # ¥ 符号用横线+竖线模拟（SVG 原图是两段 path）
    # 横线1: 中部 "V"
    line_w = max(2, int(s(6)))
    # 竖线
    d.line([(s(128), s(48)), (s(128), s(88))], fill="#7C2D12", width=line_w)
    # 上方 "V" 形 (左上 114,58 右上 150,58 底 128,72)
    d.line([(s(114), s(58)), (s(128), s(72))], fill="#7C2D12", width=max(2, int(s(5))))
    d.line([(s(142), s(58)), (s(128), s(72))], fill="#7C2D12", width=max(2, int(s(5))))
    # 横线
    d.line([(s(114), s(72)), (s(142), s(72))], fill="#7C2D12", width=max(2, int(s(5))))
    d.line([(s(114), s(82)), (s(142), s(82))], fill="#7C2D12", width=max(2, int(s(5))))

    return img


def main():
    # 生成多尺寸
    sizes = [16, 24, 32, 48, 64, 128, 256]
    # PIL 要求第一张图是最大的，sizes 参数用它来 resize 嵌入
    base = draw_icon(256)
    base.save(
        "icon.ico",
        format="ICO",
        sizes=[(s, s) for s in sizes],
    )
    # 额外保存一份 PNG 供 web 用
    base.save("icon.png", format="PNG")
    print("生成完成: icon.ico, icon.png")


if __name__ == "__main__":
    main()
