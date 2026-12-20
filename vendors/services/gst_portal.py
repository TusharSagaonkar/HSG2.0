"""GST portal adapter based on shubham-dube/GST-Verification-API.

Portal endpoints are unofficial and can change. CAPTCHA stays manual; this
client only carries the portal cookies between the two documented requests.
"""

import base64
from http.cookiejar import Cookie

import requests


class GSTPortalUnavailable(RuntimeError):
    pass


class GSTPortalClient:
    base_url = "https://services.gst.gov.in/services"
    timeout = 20

    def fetch_captcha(self):
        session = requests.Session()
        try:
            session.get(f"{self.base_url}/searchtp", timeout=self.timeout)
            response = session.get(f"{self.base_url}/captcha", timeout=self.timeout)
            response.raise_for_status()
            encoded = base64.b64encode(response.content).decode("ascii")
            return f"data:{response.headers.get('Content-Type', 'image/png')};base64,{encoded}", self._cookies(session)
        except requests.RequestException as exc:
            raise GSTPortalUnavailable("Could not fetch CAPTCHA from the GST portal.") from exc

    def verify(self, *, gstin, captcha, cookies):
        session = requests.Session()
        for item in cookies:
            session.cookies.set(item["name"], item["value"], domain=item.get("domain", "services.gst.gov.in"), path=item.get("path", "/"))
        try:
            response = session.post(
                f"{self.base_url}/api/search/taxpayerDetails",
                json={"gstin": gstin.upper().strip(), "captcha": captcha.strip()},
                timeout=self.timeout,
            )
            response.raise_for_status()
            data = response.json()
            if not isinstance(data, dict) or data.get("error"):
                raise GSTPortalUnavailable(data.get("error", "GST portal returned an invalid response."))
            return data
        except (requests.RequestException, ValueError) as exc:
            raise GSTPortalUnavailable("GSTIN verification failed. Refresh the CAPTCHA and try again.") from exc

    @staticmethod
    def _cookies(session):
        return [{"name": c.name, "value": c.value, "domain": c.domain, "path": c.path} for c in session.cookies]
