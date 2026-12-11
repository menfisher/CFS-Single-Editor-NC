from fastapi.templating import Jinja2Templates

from app.services.address_format import address_label_html, address_label_plain, address_label_stored
from mobile.config import TEMPLATES_DIR

templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
templates.env.globals["address_label_html"] = address_label_html
templates.env.globals["address_label_plain"] = address_label_plain
templates.env.globals["address_label_stored"] = address_label_stored
