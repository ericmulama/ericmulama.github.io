"""Check local links and assets in the GitHub Pages source."""

import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

ROOT = Path(__file__).resolve().parents[2]
SITE = "https://ericmulama.github.io"
CSS_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
CSS_URL = re.compile(
    r"""url\(\s*(?:"([^"]*)"|'([^']*)'|([^)\s]+))\s*\)""",
    re.IGNORECASE,
)


def srcset_urls(srcset):
    while srcset := srcset.lstrip(" \t\n\r\f,"):
        parts = srcset.split(maxsplit=1)
        url = parts[0]
        remaining = parts[1] if len(parts) > 1 else ""
        yield url.rstrip(",")
        srcset = remaining if url.endswith(",") else remaining.partition(",")[2]


class Page(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.anchors = set()
        self.references = []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        line, _ = self.getpos()
        for key, value in attrs:
            if not value:
                continue
            if key == "id" or (tag == "a" and key == "name"):
                self.anchors.add(value)
            elif key in {"href", "src", "poster"}:
                self.references.append((line, value))
            elif key == "srcset":
                self.references.extend((line, url) for url in srcset_urls(value))


def references_from_css(css):
    # Preserve line numbers when removing comments.
    css = CSS_COMMENT.sub(lambda match: "\n" * match[0].count("\n"), css)
    for match in CSS_URL.finditer(css):
        url = next(value for value in match.groups() if value is not None)
        if not url.startswith("#"):
            yield css.count("\n", 0, match.start()) + 1, url


def check_target(source, reference, pages):
    target_url = urlsplit(urljoin(f"{SITE}/{source}", reference.strip()))
    if target_url.scheme not in {"http", "https"} or target_url.netloc != urlsplit(SITE).netloc:
        return None

    target = (ROOT / unquote(target_url.path).lstrip("/")).resolve()
    if not target.is_relative_to(ROOT):
        return "path points outside the site"
    if target.is_dir():
        target = target / "index.html"
    if not target.is_file():
        return "target file is missing"

    fragment = unquote(target_url.fragment).split(":~:", 1)[0]
    page = pages.get(target.relative_to(ROOT).as_posix())
    if page and fragment and fragment.lower() != "top" and fragment not in page.anchors:
        return f"anchor #{fragment} is missing"
    return None


def site_files(suffix):
    for path in sorted(ROOT.rglob(f"*{suffix}")):
        if all(not part.startswith(".") for part in path.relative_to(ROOT).parts):
            yield path.relative_to(ROOT).as_posix(), path.read_text(encoding="utf-8-sig")


def main():
    pages = {path: Page(html) for path, html in site_files(".html")}
    if "index.html" not in pages:
        print("index.html is missing.")
        return 1

    references = {path: page.references for path, page in pages.items()}
    references.update({path: references_from_css(css) for path, css in site_files(".css")})
    errors = []
    for path, links in references.items():
        for line, link in links:
            if problem := check_target(path, link, pages):
                errors.append(f"{path}:{line}: {problem}: {link}")
    if errors:
        print("\n".join(errors))
        return 1

    print(f"Checked local links and assets across {len(pages)} HTML pages.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
