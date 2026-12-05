
import json
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

from config import GEMINI_API_KEY

url = "https://generativelanguage.googleapis.com/v1beta/models?pageSize=2"

request = Request(
    url,
    headers={
        "x-goog-api-key": GEMINI_API_KEY,
        "Content-Type": "application/json",
    },
    method="GET",
)

try:
    with urlopen(request, timeout=20) as response:
        print("HTTP STATUS:", response.status)
        data = json.loads(response.read().decode())
        print("AUTHENTICATION: SUCCESS")
        print("AVAILABLE MODELS:")
        for model in data.get("models", []):
            print("-", model.get("name"))

except HTTPError as error:
    print("HTTP STATUS:", error.code)
    print("GOOGLE ERROR:")
    print(error.read().decode())

except URLError as error:
    print("NETWORK ERROR:", error.reason)
