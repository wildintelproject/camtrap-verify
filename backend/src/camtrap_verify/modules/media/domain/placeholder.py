"""The picture shown in place of a remote photo that cannot be had."""


def error_image(label: str) -> tuple[bytes, str]:
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="320" height="240">
  <rect width="320" height="240" fill="#e8e8e8"/>
  <text x="160" y="110" text-anchor="middle" font-family="sans-serif"
        font-size="13" fill="#999">Image unavailable</text>
  <text x="160" y="130" text-anchor="middle" font-family="sans-serif"
        font-size="11" fill="#bbb">{label}</text>
</svg>"""
    return svg.encode(), "image/svg+xml"
