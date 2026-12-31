import base64, pathlib
here = pathlib.Path(__file__).resolve().parent
font = base64.b64encode((here / "r.woff2").read_bytes()).decode()
css = '@font-face{font-family:"Rozha";src:url(data:font/woff2;base64,%s) format("woff2")}' % font
(here.parent / "demo.html").write_text((here / "page.html").read_text(encoding="utf-8").replace("__FONTS__", css), encoding="utf-8")
