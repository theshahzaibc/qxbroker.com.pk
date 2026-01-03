import json
import logging
import requests
from jinja2 import Template
from fastapi import FastAPI, Request, Response
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from fastapi.responses import RedirectResponse
import os
from dotenv import load_dotenv
from data import articles_
from datetime import date, datetime
from urllib.parse import urlparse
from utils.translator import Translator

load_dotenv()
REF_URL = os.getenv('REF_URL')
CUSTOM_DOMAIN = os.getenv('CUSTOM_DOMAIN')
BASE_URL = "https://www.quotexbroker.pk"
RENDER_API_KEY = os.getenv('RENDER_API_KEY')
SERVICE_ID = os.getenv('SERVICE_ID')
SOURCE_ = json.loads(os.getenv('SOURCE'))

BASE_DIR = os.path.dirname(os.path.realpath(__file__))
I18N_DIR = os.path.join(BASE_DIR, "i18n")

render_url = f"https://api.render.com/v1/services/{SERVICE_ID}/env-vars"
headers = {
    "Authorization": f"Bearer {RENDER_API_KEY}",
    "Content-Type": "application/json"
}

app = FastAPI()
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

SUPPORTED_LANGS = ["en", "fr", "de", "ar", "fa", "ur", "es", "hi"]


@app.middleware("http")
async def redirect_to_custom_domain(request: Request, call_next):
    host = request.headers.get("host", "")
    if host.endswith("onrender.com"):
        url = str(request.url).replace(host, CUSTOM_DOMAIN)
        return RedirectResponse(url=url, status_code=301)
    response = await call_next(request)
    if "go" in request.url.path:
        response.headers["Referrer-Policy"] = "no-referrer"
    return response


def get_lang_from_cookie(request: Request, default="en"):
    return request.cookies.get("lang", default)


@app.middleware("http")
async def language_redirect_middleware(request: Request, call_next):
    path = request.url.path.strip("/")  # remove leading/trailing slash

    # Ignore static / api / assets
    if path.startswith(("static", "api", "assets", "favicon.ico", "set-language", "sitemap.xml")):
        return await call_next(request)

    # Split first segment
    parts = path.split("/")
    first_segment = parts[0] if parts else ""

    # Already language-prefixed? No redirect needed
    if first_segment in SUPPORTED_LANGS:
        response = await call_next(request)
        if "go" in path:
            response.headers["Referrer-Policy"] = "no-referrer"
        return response

    # Read cookie, fallback to en
    lang = request.cookies.get("lang", "en")
    if lang not in SUPPORTED_LANGS:
        lang = "en"

    # Rebuild path with cookie language
    new_path = f"/{lang}/{path}" if path else f"/{lang}/"
    response = RedirectResponse(url=new_path, status_code=302)
    if "go" in path:
        response.headers["Referrer-Policy"] = "no-referrer"
    return response


async def update_env_development(source_dump):
    resp = requests.get(render_url, headers=headers)
    resp.raise_for_status()
    env_vars = resp.json()
    PAYLOAD_ = []
    TARGET_KEY = "SOURCE"
    NEW_VALUE = source_dump
    for env in env_vars:
        if env["envVar"]["key"] == TARGET_KEY:
            env["envVar"]["value"] = NEW_VALUE
        PAYLOAD_.append({"key": env["envVar"]["key"], "value": env["envVar"]["value"]})
    response = requests.put(render_url, headers=headers, json=PAYLOAD_)
    response.raise_for_status()
    if response.status_code == 200:
        logging.info("✅ Environment variables updated successfully")
    else:
        logging.error("❌ Failed: {} {}".format(response.status_code, response.text))


async def is_found_lang(lang):
    path = os.path.join(I18N_DIR, f"{lang}.json")
    if not os.path.exists(path):
        return False
    return True


@app.get("/{lang}/quotex-market/", response_class=HTMLResponse)
async def market(request: Request, lang: str):
    data = Translator(lang)
    return templates.TemplateResponse("market.html", {"request": request, "ref_url": REF_URL, "data": data.tr()})


@app.get("/{lang}/quotex-trading/", response_class=HTMLResponse)
async def trading(request: Request, lang: str = None):
    data = Translator(lang)
    return templates.TemplateResponse("quotex-trading.html",
                                      {"request": request, "ref_url": REF_URL, "data": data.tr()})


@app.get("/{lang}/quotex-demo/", response_class=HTMLResponse)
async def demo_account(request: Request, lang: str = None):
    data = Translator(lang)
    return templates.TemplateResponse("quotex-demo.html", {"request": request, "ref_url": REF_URL, "data": data.tr()})


@app.get("/{lang}/quotex-login/", response_class=HTMLResponse)
async def demo_account(request: Request, lang: str = None):
    data = Translator(lang)
    return templates.TemplateResponse("quotex-login.html", {"request": request, "ref_url": REF_URL, "data": data.tr()})


@app.get("/{lang}/qxbroker-com/", response_class=HTMLResponse)
async def qxbrokercom(request: Request, lang: str = None):
    data = Translator(lang)
    return templates.TemplateResponse("qxbrokercom.html", {"request": request, "ref_url": REF_URL, "data": data.tr()})


async def process_data(data, context):
    """Recursively renders Jinja2 logic in nested dictionaries."""
    if isinstance(data, dict):
        return {k: await process_data(v, context) for k, v in data.items()}
    elif isinstance(data, str) and ("{% " in data or "{{ " in data):
        # Only render if it looks like a Jinja2 template
        return Template(data).render(**context)
    return data


@app.get("/{lang}/quotex/promo-code/", response_class=HTMLResponse)
async def promo_codes(request: Request, lang: str = None):
    data = Translator(lang)
    today = date.today()
    xmas_target_date = date(2025, 12, 27)
    supper_target_date = date(2025, 12, 27)
    is_xmas_ended = xmas_target_date <= today
    is_super_ended = supper_target_date <= today

    context_vars = {
        "is_xmas_ended": is_xmas_ended,
        "is_super_ended": is_super_ended
    }
    data_ = data.tr()
    final_data = await process_data(data_, context_vars)

    return templates.TemplateResponse(
        "promo.html",
        {
            "request": request,
            "ref_url": REF_URL,
            "data": final_data
        }
    )


@app.get("/{lang}/quotex/weekly-promo-code-bonus-today/", response_class=HTMLResponse)
async def weekly_promo_codes(request: Request, lang: str = None):
    data = Translator(lang)
    today = date.today()
    xmas_target_date = date(2025, 12, 27)
    supper_target_date = date(2025, 12, 27)
    is_xmas_ended = xmas_target_date <= today
    is_super_ended = supper_target_date <= today

    context_vars = {
        "is_xmas_ended": is_xmas_ended,
        "is_super_ended": is_super_ended
    }
    data_ = data.tr()
    final_data = await process_data(data_, context_vars)

    return templates.TemplateResponse(
        "promo2.html",
        {
            "request": request,
            "ref_url": REF_URL,
            "data": final_data
        }
    )


@app.get("/{lang}/about-quotex-pakistan/", response_class=HTMLResponse)
async def about(request: Request, lang: str = None):
    data_ = Translator(lang)
    return templates.TemplateResponse("about.html", {"request": request, "ref_url": REF_URL, "data": data_.tr()})


@app.get("/{lang}/faqs/", response_class=HTMLResponse)
async def faqs(request: Request, lang: str = None):
    data_ = Translator(lang)
    return templates.TemplateResponse("faqs.html", {"request": request, "ref_url": REF_URL, "data": data_.tr()})


@app.get("/{lang}/blog/", response_class=HTMLResponse)
async def blog(request: Request, lang: str = None):
    data = Translator(lang)
    return templates.TemplateResponse("blog.html", {"request": request, "ref_url": REF_URL, "data": data.tr()})


@app.get("/{lang}/article/", response_class=HTMLResponse)
async def base_article(request: Request):
    return templates.TemplateResponse("article.html", {"request": request, "ref_url": REF_URL})


@app.get('/{lang}/go/quotex/')
async def goto(response: Response):
    response.headers["Referrer-Policy"] = "no-referrer"
    return RedirectResponse(REF_URL, status_code=302)


@app.get('/{lang}/go/quotex/{slug}/')
async def goto(slug: str, response: Response):
    response.headers["Referrer-Policy"] = "no-referrer"
    return RedirectResponse(REF_URL, status_code=302)


@app.exception_handler(404)
async def custom_404_handler(request: Request, exec):
    if request.url.path.strip("/").startswith(("static", "api", "assets", "favicon.ico", "set-language", "sitemap.xml")):
        html_404 = """<h1>NOT FOUND</h1>"""
        return Response(html_404)
    response = RedirectResponse(REF_URL, status_code=302)
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.api_route("/{lang}/health", methods=["GET", "HEAD", "POST", "PUT"])
async def health_check():
    return {"status": "ok"}


@app.api_route("/api/")
async def api_data(key: str = None):
    if key == "QXPROFITKING":
        resp = requests.get(render_url, headers=headers)
        resp.raise_for_status()
        env_vars = resp.json()
        return env_vars
    return {"message": "Invalid gateway"}


def generate_sitemap():
    sitemap_entries = []

    for ar in articles_:
        url_slug = ar["url"]
        lastmod_ = datetime.today().strftime("%Y-%m-%d")
        lastmod = "2026-01-01"
        entry = f"  <url>\n"
        entry += f"    <loc>{BASE_URL}/en/{url_slug}/</loc>\n"
        entry += f"    <changefreq>{ar["changefreq"]}</changefreq>\n"
        if "daily" in ar["changefreq"] or "weekly" in ar["changefreq"]:
            entry += "<priority>1.0</priority>\n"
            entry += f"    <lastmod>{lastmod_}</lastmod>\n"
        else:
            entry += f"    <lastmod>{lastmod}</lastmod>\n"
        for lang in SUPPORTED_LANGS:
            entry += f'    <xhtml:link rel="alternate" hreflang="{lang}" href="{BASE_URL}/{lang}/{url_slug}/" />\n'

        entry += "  </url>\n"
        sitemap_entries.append(entry)

    sitemap_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
    <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"
            xmlns:xhtml="http://www.w3.org/1999/xhtml">
    {''.join(sitemap_entries)}</urlset>
    """
    return sitemap_xml


@app.get("/sitemap.xml", response_class=HTMLResponse)
async def sitemap():
    xml_content = generate_sitemap()
    return Response(content=xml_content, media_type="application/xml")


@app.get("/set-language/{lang}/")
async def set_language(lang: str, request: Request):
    if lang not in SUPPORTED_LANGS:
        lang = "en"
        # Determine current path
    referer = request.headers.get("referer", "/")
    parsed = urlparse(referer)
    path = parsed.path
    parts = path.strip("/").split("/")
    if parts and parts[0] in SUPPORTED_LANGS:
        parts[0] = lang
    else:
        parts = [lang] + parts if parts[0] != "" else [lang]

    new_path = "/" + "/".join(parts)

    # Optional: keep query string
    if parsed.query:
        new_path += "?" + parsed.query

    response = RedirectResponse(url=new_path, status_code=302)
    response.set_cookie("lang", lang, path="/", max_age=31536000)
    return response


@app.get("/{lang}/", response_class=HTMLResponse)
async def index(request: Request, sr: str = None, lang: str = None):
    if sr:
        SOURCE_[sr] = int(SOURCE_[sr] if sr in SOURCE_ else 0) + 1
        source_dump = json.dumps(SOURCE_)
        await update_env_development(source_dump)
    data_ = Translator(lang)
    return templates.TemplateResponse("index.html", {"request": request, "ref_url": REF_URL, "data": data_.tr()})


@app.get("/{lang}/{ar_slug}/", response_class=HTMLResponse)
async def article(request: Request, ar_slug: str, lang: str = None):
    data_ = Translator(lang)
    articles = data_.tr()["articles"]
    page = [ar for ar in articles if ar['slug'] == ar_slug]
    if not len(page):
        return RedirectResponse(REF_URL, status_code=302)
    return templates.TemplateResponse("article.html",
                                      {"request": request, "ref_url": REF_URL, "data": data_.tr(), "ar": page[0]})
